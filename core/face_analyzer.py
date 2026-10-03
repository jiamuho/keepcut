"""
人脸检测、关键点定位与多维质量评估引擎 (Face Analyzer & Quality Evaluator)
基于 OpenCV YuNet 深度学习模型，针对单人写真进行毫秒级眼部开合、焦点锐度与表情质检
"""

import math
from pathlib import Path
from typing import List, Optional, Tuple
import cv2
import numpy as np

from core.data_models import FaceMetric, ImageItem
from utils.image_io import ImageIO


class FaceAnalyzer:
    """人脸与画质多维质检器"""

    # 3D 通用人脸基准模型 (OpenCV 图像标准系: X 向右, Y 向下, Z 向前)
    _MODEL_POINTS_3D = np.array([
        [-30.0, -30.0, -30.0],  # 右眼 (图像视角左侧)
        [30.0, -30.0, -30.0],   # 左眼 (图像视角右侧)
        [0.0, 0.0, 0.0],        # 鼻尖
        [-25.0, 40.0, -20.0],   # 右嘴角
        [25.0, 40.0, -20.0]     # 左嘴角
    ], dtype=np.float64)

    def __init__(
        self,
        model_path: Optional[str | Path] = None,
        score_threshold: float = 0.58,
        nms_threshold: float = 0.3,
        sharpness_threshold: float = 40.0,
        blink_threshold: float = 0.35,
    ):
        """
        :param model_path: YuNet ONNX 模型路径
        :param score_threshold: 人脸置信度阈值 (0.58，彻底杜绝衣褶/鞋靴/树皮伪检出)
        :param nms_threshold: 非极大值抑制阈值
        :param sharpness_threshold: 人眼区域拉普拉斯方差脱焦下限阈值
        :param blink_threshold: 眼睛开合度下限阈值 (低于此值判定为闭眼)
        """
        if model_path is None:
            model_path = Path(__file__).resolve().parent.parent / "assets" / "models" / "face_detection_yunet_2023mar.onnx"

        self.model_path = Path(model_path)
        self.score_threshold = score_threshold
        self.nms_threshold = nms_threshold
        self.sharpness_threshold = sharpness_threshold
        self.blink_threshold = blink_threshold

        self._detector: Optional[cv2.FaceDetectorYN] = None
        self._init_detector()

    def _init_detector(self):
        """初始化 YuNet 检测器 (支持中文工作区路径安全加载)"""
        if self.model_path.exists():
            try:
                import tempfile
                import shutil
                # 针对 Windows OpenCV C++ 无法打开含中文字符 ONNX 路径的致命底层 Bug，
                # 将模型自动镜像至系统纯 ASCII 临时目录供 OpenCV 解析
                safe_model_path = self.model_path
                try:
                    str(self.model_path).encode("ascii")
                except UnicodeEncodeError:
                    temp_dir = Path(tempfile.gettempdir()) / "keepcut_models"
                    temp_dir.mkdir(parents=True, exist_ok=True)
                    safe_temp_file = temp_dir / self.model_path.name
                    if not safe_temp_file.exists() or safe_temp_file.stat().st_size != self.model_path.stat().st_size:
                        shutil.copy2(self.model_path, safe_temp_file)
                    safe_model_path = safe_temp_file

                self._detector = cv2.FaceDetectorYN.create(
                    str(safe_model_path),
                    "",
                    (640, 640),
                    self.score_threshold,
                    self.nms_threshold,
                    5000
                )
            except Exception as e:
                print(f"[FaceAnalyzer] 警告: 无法初始化 YuNet 检测器: {e}")
                self._detector = None
        else:
            print(f"[FaceAnalyzer] 警告: 未找到模型文件: {self.model_path}")

    @staticmethod
    def _noise_resilient_laplacian_var(gray: np.ndarray) -> float:
        """
        抗噪点拉普拉斯方差：先施加轻量高斯预滤波 (3×3, σ=0.8)
        压制高 ISO 传感器热噪点的单像素尖刺，再计算真正的光学边缘高频梯度方差。
        避免噪点密集的脱焦废片因高频噪声虚高而反超合焦纯净照片。
        """
        denoised = cv2.GaussianBlur(gray, (3, 3), 0.8)
        return float(cv2.Laplacian(denoised, cv2.CV_64F).var())

    def analyze_image(self, item: ImageItem) -> ImageItem:
        """
        全流程分析单张照片的主体人脸质量与画质，并将结果回填至 item。
        包含四向自动旋转人脸自适应识别，彻底解决相机竖拍横置漏检问题。
        """
        img = ImageIO.read_cv2(item.jpg_path)
        if img is None:
            item.is_vetoed = True
            item.veto_reason = "坏损文件"
            return item

        h, w = img.shape[:2]
        
        # 1. 缩放用于人脸检测 (长边限制在 1280px，保证速度)
        scale = 1.0
        max_dim = max(h, w)
        if max_dim > 1280:
            scale = 1280.0 / max_dim
            detect_w = int(w * scale)
            detect_h = int(h * scale)
            small_img = cv2.resize(img, (detect_w, detect_h), interpolation=cv2.INTER_AREA)
        else:
            detect_w, detect_h = w, h
            small_img = img

        # 首先在默认方向进行检测
        faces = self._detect_faces(small_img, detect_w, detect_h, scale)
        best_angle = 0

        # 四向自适应人脸直立化：仅在横构图相机直出 (w > h) 且未检出人脸时，尝试 90°/270° 顺逆时针检测
        # 要求检测出的候选人脸具备高置信度 (>= 0.65)，彻底杜绝竖构图照片因树影/衣褶触发伪人脸误旋转 270°
        if not faces and w > h:
            rotations = [
                (90, cv2.ROTATE_90_CLOCKWISE),
                (270, cv2.ROTATE_90_COUNTERCLOCKWISE),
            ]
            for angle, rot_code in rotations:
                test_small = cv2.rotate(small_img, rot_code)
                th, tw = test_small.shape[:2]
                test_faces = self._detect_faces(test_small, tw, th, scale)
                if test_faces and max(f.confidence for f in test_faces) >= 0.65:
                    faces = test_faces
                    best_angle = angle
                    # 将高清原图同步旋转为真身直立朝向
                    img = cv2.rotate(img, rot_code)
                    break

        item.rotation_angle = best_angle
        item.faces = faces

        # 始终计算全图全局拉普拉斯清晰度并挂载至 item (抗噪点预滤波)
        gray = cv2.cvtColor(small_img, cv2.COLOR_BGR2GRAY)
        global_sharpness = self._noise_resilient_laplacian_var(gray)
        item.global_sharpness = global_sharpness

        # 过滤远景背景路人/微小背景噪点 (如远景虚化人流，高分辨率下相对高或面积极小)
        def _is_distant_bystander(f: FaceMetric) -> bool:
            bw = f.bbox[2] - f.bbox[0]
            bh = f.bbox[3] - f.bbox[1]
            return (bh / max(h, w) < 0.020) or ((bw * bh) / (w * h) < 0.0006)

        subject_faces = [f for f in faces if not _is_distant_bystander(f)]

        if not subject_faces:
            # 单人写真未检出前景主体正脸时 (如模特走道远景背影，或仅背景有虚化微小路人)
            if global_sharpness < self.sharpness_threshold * 0.5:
                item.is_vetoed = True
                item.veto_reason = "画面模糊"
            else:
                # 全图清晰的无正脸照片 (如纯背影氛围照 / 环境空镜大片)
                item.is_back_view = True
            item.primary_face = None
            self._cache_image_buffers(item, img)
            return item

        # 2. 选取主体人脸：
        # 过滤极低置信度的噪点 (若存在 >= 0.60 的高置信人脸，丢弃 < 0.50 的疑似伪检出)
        high_conf_faces = [f for f in subject_faces if f.confidence >= 0.60]
        valid_faces = high_conf_faces if high_conf_faces else subject_faces

        for f in valid_faces:
            if self._check_is_back_view(img, f):
                f.is_back_view = True

        frontal_faces = [f for f in valid_faces if not f.is_back_view]
        candidate_pool = frontal_faces if frontal_faces else valid_faces

        # 综合置信度与有效面积选取主体人脸：置信度平方权重，彻底压制大面积但低置信度的树冠/背景噪点
        def _face_priority_score(face: FaceMetric) -> float:
            bw = max(1.0, float(face.bbox[2] - face.bbox[0]))
            bh = max(1.0, float(face.bbox[3] - face.bbox[1]))
            area = max(0.0, float(bw * bh))
            aspect = bh / bw
            # 低置信度异常长宽比 (非正常人脸长宽比) 惩罚，防止低置信度超大背景噪点框误选
            aspect_penalty = 0.2 if (face.confidence < 0.50 and (aspect > 1.8 or aspect < 0.55)) else 1.0
            return float((face.confidence ** 2) * math.sqrt(area) * aspect_penalty)

        primary = max(candidate_pool, key=_face_priority_score)
        
        # 挂载 5 个关键点坐标供特写控件高倍率放大
        raw_landmarks = getattr(primary, "_landmarks", None)
        if raw_landmarks is not None:
            primary.landmarks = raw_landmarks.tolist()

        item.primary_face = primary

        # 3. 提取主体人脸或背影详细指标
        self._evaluate_face_details(img, primary)
        if primary.is_back_view:
            item.is_back_view = True

        # 3b. 多人合影检测与联合面部质检
        # 当检测到 ≥2 张有效前景人脸时，标记为合影并对所有人脸做质检
        foreground_faces = [f for f in candidate_pool if not f.is_back_view and f is not primary]
        if foreground_faces and not primary.is_back_view:
            item.is_group_photo = True
            for sec_face in foreground_faces:
                self._evaluate_face_details(img, sec_face)

        # 4. 双层漏斗硬门槛检票：清晰度为物理基石，优先判定焦点；背影人像豁免闭眼淘汰，仅检验主体焦点
        if not primary.is_back_view:
            if primary.is_defocused:
                item.is_vetoed = True
                item.veto_reason = "焦点脱焦"
            elif primary.is_blinking and not primary.is_smiling_eye:
                item.is_vetoed = True
                item.veto_reason = "闭眼"
        else:
            if primary.is_defocused:
                item.is_vetoed = True
                item.veto_reason = "发丝脱焦"

        # 4b. 合影联合否决：任一前景人脸闭眼/脱焦 → 整张照片被否决
        if item.is_group_photo and not item.is_vetoed:
            for sec_face in foreground_faces:
                if sec_face.is_defocused:
                    item.is_vetoed = True
                    item.veto_reason = "合影成员脱焦"
                    break
                if sec_face.is_blinking and not sec_face.is_smiling_eye:
                    item.is_vetoed = True
                    item.veto_reason = "合影成员闭眼"
                    break

        self._cache_image_buffers(item, img)
        return item

    def _cache_image_buffers(self, item: ImageItem, img: np.ndarray):
        """
        在后台分析线程内直接利用当前在内存中的 img 提取全图缩略图和 1.35x 头肩特写图，
        存入 ImageIO 内存缓存池，彻底终结前台主线程切组时的磁盘读取卡顿
        """
        try:
            h, w = img.shape[:2]
            # 1. 缓存全图缩略图 (限制长边在 1000px，内存占用极小约 1.5MB)
            scale = min(1000.0 / max(h, w), 1.0)
            if scale < 1.0:
                preview_bgr = cv2.resize(img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
            else:
                preview_bgr = img
            preview_rgb = cv2.cvtColor(preview_bgr, cv2.COLOR_BGR2RGB)
            ImageIO.set_preview_buffer(item.stem, preview_rgb)

            # 2. 缓存人脸 1.35x 头肩特写质检图
            primary = item.primary_face or (item.faces[0] if item.faces else None)
            if primary and primary.bbox and len(primary.bbox) == 4:
                x1, y1, x2, y2 = primary.bbox
                bw, bh = x2 - x1, y2 - y1
                cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
                face_size = max(bw, bh)
                side = int(face_size * 1.35)
                crop_cx = cx
                crop_cy = int(cy - face_size * 0.05)
                crop_x1 = max(0, crop_cx - side // 2)
                crop_y1 = max(0, crop_cy - side // 2)
                crop_x2 = min(w, crop_cx + side // 2)
                crop_y2 = min(h, crop_cy + side // 2)
                crop = img[crop_y1:crop_y2, crop_x1:crop_x2]
                if crop is not None and crop.size > 0:
                    crop_rgb = cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)
                    ch, cw = crop_rgb.shape[:2]
                    # 限制在特写视口范围 360x240
                    scale_f = min(360.0 / cw, 240.0 / ch, 1.0)
                    if scale_f < 1.0:
                        crop_small = cv2.resize(crop_rgb, (int(cw * scale_f), int(ch * scale_f)), interpolation=cv2.INTER_AREA)
                    else:
                        crop_small = crop_rgb
                    ImageIO.set_face_crop_buffer(item.stem, crop_small)
        except Exception as e:
            print(f"[FaceAnalyzer] 内存缓存提取异常 {item.stem}: {e}")

    def _detect_faces(self, img: np.ndarray, det_w: int, det_h: int, scale: float) -> List[FaceMetric]:
        """执行人脸检测并将坐标还原至原图尺度"""
        if self._detector is None:
            return []

        self._detector.setInputSize((det_w, det_h))
        _, detected = self._detector.detect(img)
        if detected is None or len(detected) == 0:
            return []

        metrics: List[FaceMetric] = []
        inv_scale = 1.0 / scale

        for raw_face in detected:
            x, y, bw, bh = raw_face[0:4] * inv_scale
            conf = float(raw_face[14])

            # 5 个关键点: 右眼, 左眼, 鼻尖, 右嘴角, 左嘴角
            landmarks = (raw_face[4:14].reshape((5, 2)) * inv_scale).astype(np.float32)

            metric = FaceMetric(
                bbox=[int(x), int(y), int(x + bw), int(y + bh)],
                confidence=conf,
            )
            # 临时挂载关键点用于后续详细分析
            metric._landmarks = landmarks
            metrics.append(metric)

        return metrics

    def _check_is_back_view(self, orig_img: np.ndarray, face: FaceMetric) -> bool:
        """
        检验人脸候选框是否为背影/后脑勺/伪检出：
        1. 姿态角异常 (Yaw / Pitch 偏角过大)
        2. 色彩构成 (深色头发占比过高且缺乏肉色皮肤)
        3. 五官几何刚性畸变 (嘴宽与眼距比例严重失调)
        """
        landmarks = getattr(face, "_landmarks", None)
        if landmarks is None or len(landmarks) < 5:
            return False

        h, w = orig_img.shape[:2]
        r_eye = landmarks[0]
        l_eye = landmarks[1]
        r_mouth = landmarks[3]
        l_mouth = landmarks[4]

        eye_dist = float(np.linalg.norm(l_eye - r_eye))
        mouth_width = float(np.linalg.norm(l_mouth - r_mouth))
        geom_ratio = mouth_width / max(eye_dist, 1e-4)

        if face.yaw == 0.0 and face.pitch == 0.0:
            yaw, pitch, roll = self._estimate_head_pose(landmarks, w, h)
            face.yaw = yaw
            face.pitch = pitch
            face.roll = roll

        x1, y1, x2, y2 = face.bbox
        crop = orig_img[max(0, y1):min(h, y2), max(0, x1):min(w, x2)]
        if crop.size == 0:
            return False

        ycrcb = cv2.cvtColor(crop, cv2.COLOR_BGR2YCrCb)
        y, cr, cb = cv2.split(ycrcb)
        skin_mask = (cr >= 133) & (cr <= 173) & (cb >= 77) & (cb <= 127)
        skin_ratio = float(np.mean(skin_mask))
        dark_ratio = float(np.mean(y < 50))

        # 几何畸变与毛发特征判断：
        # 1. 强特征背影：极少皮肤 (skin < 10%) 且深色毛发为主 (dark > 35%)
        if skin_ratio < 0.10 and dark_ratio > 0.35:
            return True
        # 2. 中置信度以下 (conf < 0.65)：五官几何严重失调或大角度背对且深色毛发超 40%
        if face.confidence < 0.65:
            if dark_ratio > 0.40 and (geom_ratio < 0.35 or abs(face.yaw) > 50.0) and skin_ratio < 0.25:
                return True
        # 3. 高置信度后脑勺：
        if dark_ratio > 0.60 and skin_ratio < 0.10:
            return True

        return False

    def _evaluate_face_details(self, orig_img: np.ndarray, face: FaceMetric):
        # 原图高精度 ROI 关键点精细校准 (耗时仅约 5-6ms)
        # 彻底消除全图 1280 降采样在长焦/侧脸时关键点漂移至眼皮褶皱上方的问题
        if self._detector is not None and face.bbox and len(face.bbox) == 4 and not getattr(face, "is_back_view", False):
            x1, y1, x2, y2 = face.bbox
            bw, bh = x2 - x1, y2 - y1
            if bw >= 40 and bh >= 40:
                pad = int(max(bw, bh) * 0.20)
                cx1, cy1 = max(0, x1 - pad), max(0, y1 - pad)
                cx2, cy2 = min(orig_img.shape[1], x2 + pad), min(orig_img.shape[0], y2 + pad)
                roi = orig_img[cy1:cy2, cx1:cx2]
                rh, rw = roi.shape[:2]
                if rw >= 30 and rh >= 30:
                    self._detector.setInputSize((rw, rh))
                    _, det = self._detector.detect(roi)
                    if det is not None and len(det) > 0:
                        best_det = max(det, key=lambda d: float(d[14]))
                        lm = (best_det[4:14].reshape((5, 2)) + np.array([cx1, cy1], dtype=np.float32))
                        face._landmarks = lm
                        face.landmarks = lm.tolist()

        landmarks = getattr(face, "_landmarks", None)
        if landmarks is None or len(landmarks) < 5:
            return

        h, w = orig_img.shape[:2]
        r_eye = landmarks[0]  # 右眼 (x, y)
        l_eye = landmarks[1]  # 左眼 (x, y)
        nose = landmarks[2]   # 鼻尖 (x, y)
        r_mouth = landmarks[3] # 右嘴角 (x, y)
        l_mouth = landmarks[4] # 左嘴角 (x, y)

        # 头部姿态估计 (Yaw, Pitch, Roll)
        yaw, pitch, roll = self._estimate_head_pose(landmarks, w, h)
        face.yaw = yaw
        face.pitch = pitch
        face.roll = roll

        # 校验是否为背影 / 侧背影
        if getattr(face, "is_back_view", False) or self._check_is_back_view(orig_img, face):
            face.is_back_view = True
            face.is_blinking = False
            face.is_smiling_eye = False
            face.eye_openness = 1.0  # 中性开合度，不扣分
            face.smile_score = 0.5   # 中性表情分

            # 计算主体发丝/头部轮廓区域的高频拉普拉斯锐度与光影
            x1, y1, x2, y2 = face.bbox
            crop = orig_img[max(0, y1):min(h, y2), max(0, x1):min(w, x2)]
            if crop.size > 0:
                gray_crop = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
                face.sharpness = self._noise_resilient_laplacian_var(gray_crop)
            else:
                face.sharpness = 0.0
            face.is_defocused = face.sharpness < (self.sharpness_threshold * 0.5)
            face.lighting_score = self._evaluate_face_lighting(orig_img, face.bbox)
            return

        # 两眼瞳孔距离
        interocular = float(np.linalg.norm(l_eye - r_eye))
        if interocular < 5.0:
            return

        # 1. 眼睛区域裁剪与清晰度/开合度计算 (根据侧脸偏航角自适应单侧巩膜判定)
        is_profile = abs(face.yaw) > 35.0
        r_sharpness, r_open = self._eval_single_eye(orig_img, r_eye, interocular, w, h, is_profile=is_profile)
        l_sharpness, l_open = self._eval_single_eye(orig_img, l_eye, interocular, w, h, is_profile=is_profile)

        # 眼部清晰度取较清晰的一只眼 (考虑侧脸光圈景深)
        face.sharpness = max(r_sharpness, l_sharpness)

        # 双眼主从眼融合策略 (针对侧脸透视、受光面与眼睫毛进行生理学自适应)
        max_open = max(r_open, l_open)
        min_open = min(r_open, l_open)

        # 真实眨眼/闭眼判定：
        # 若双眼中即使最睁开的一只眼仍不足 0.35，必定为闭眼、半闭眼或抓拍眨眼中途
        is_both_closed = max_open < 0.35

        if max_open >= 0.45:
            face.is_blinking = False
            # 侧脸视角下，以受光/朝向镜头的主眼为主 (70%)，兼顾从眼
            face.eye_openness = float(0.70 * max_open + 0.30 * min_open)
        else:
            face.eye_openness = float(0.50 * max_open + 0.50 * min_open)
            face.is_blinking = is_both_closed or (face.eye_openness < self.blink_threshold)

        # 2. 嘴角上扬与笑容指数 (Smile Intensity)
        mouth_width = float(np.linalg.norm(l_mouth - r_mouth))
        mouth_ratio = mouth_width / max(interocular, 1e-4)

        # 嘴角向上相对鼻尖与眼位的几何高度
        # 真实展颜欢笑时嘴角明显向两侧扩展 (mouth_ratio > 0.88) 且向上提拉
        mouth_center_y = (r_mouth[1] + l_mouth[1]) * 0.5
        mouth_lift = (nose[1] - mouth_center_y) / max(interocular, 1e-4)
        
        # 人类静息嘴宽比约为 0.82，只有明显展颜笑时才提升至 0.95+
        raw_smile = (mouth_ratio - 0.82) * 3.0 + (mouth_lift + 0.52) * 2.0
        face.smile_score = float(np.clip(raw_smile, 0.0, 1.0))

        # 侧脸视角下，水平两眼距离被视角缩短 (Perspective Foreshortening)，采用脸部纵向尺度归一化
        face_h = (face.bbox[3] - face.bbox[1]) if (face.bbox and len(face.bbox) == 4) else interocular * 2.5
        eff_scale = max(interocular / max(0.2, math.cos(math.radians(face.yaw))), face_h * 0.35) if is_profile else interocular

        # 2b. 神态自然度评估 (Expression Naturalness)
        # 区分"沉静自然"（高级冷艳/松弛/法式情绪片）与"怪表情崩坏"（讲话中途/不对称张嘴）
        # 嘴角左右高度差 → 不对称惩罚（歪嘴、单侧嘟嘴、讲话中途单侧开合）
        mouth_asym = abs(float(r_mouth[1] - l_mouth[1])) / max(eff_scale, 1e-4)
        # 嘴巴张开程度：鼻尖与嘴中心的纵向距离异常大意味着大张嘴（尖叫/哈欠/讲话）
        mouth_open_ratio = max(0.0, (mouth_center_y - nose[1]) / max(eff_scale, 1e-4) - 0.70)

        if face.smile_score >= 0.40:
            # 明确笑容时，自然度高
            face.expression_naturalness = float(np.clip(0.80 + face.smile_score * 0.20, 0.80, 1.0))
        elif mouth_asym > 0.12 or mouth_open_ratio > 0.15:
            # 嘴型不对称或异常张嘴 → 讲话/怪表情惩罚
            penalty = min(0.40, mouth_asym * 2.0 + mouth_open_ratio * 1.5)
            face.expression_naturalness = float(np.clip(0.50 - penalty, 0.05, 0.45))
        else:
            # 沉静闭嘴、面部对称 → 自然中性神态，给予合理基础分
            face.expression_naturalness = float(np.clip(0.55 + (1.0 - mouth_asym * 5.0) * 0.15, 0.45, 0.70))

        # 3. 杜氏微笑 (Duchenne Smile) 月牙笑眼保护机制
        # 摄影审美核心：在自然展颜欢笑 (smile_score >= 0.35) 且双眼自然微弯时，激活笑眼保护
        # 绝不容许单眼闭合、眼神耷拉或风吹挤眼的表情废片滥用笑眼免死金牌
        is_genuine_smile = face.smile_score >= 0.35
        is_symmetric_crescent = (max_open >= 0.18 and min_open >= 0.08 and abs(r_open - l_open) < 0.30)

        if is_genuine_smile and is_symmetric_crescent:
            face.is_smiling_eye = True
            face.is_blinking = False
        else:
            face.is_smiling_eye = False

        face.is_defocused = face.sharpness < self.sharpness_threshold
        face.lighting_score = self._evaluate_face_lighting(orig_img, face.bbox)

    def _evaluate_face_lighting(self, orig_img: np.ndarray, bbox: List[int]) -> float:
        """
        人像摄影面部光影质感与曝光评估：
        1. 面部中段亮度 (110~170 为柔美高调/正常曝光黄金区)
        2. 过曝死白/高光溢出严厉惩罚 (检出额头/鼻梁等过曝 > 248)
        3. 死黑欠曝/泥泞阴影惩罚 (阴影死黑 < 25)
        4. 面部光影立体度 (适度对比度赋予骨相立体感)
        """
        h, w = orig_img.shape[:2]
        x1, y1, x2, y2 = bbox
        crop = orig_img[max(0, y1):min(h, y2), max(0, x1):min(w, x2)]
        if crop.size == 0:
            return 75.0

        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        mean_lum = float(np.mean(gray))
        std_lum = float(np.std(gray))

        # 1. 均值亮度黄金区间 (以 135 为中心，110~165 属于自然通透人像曝光)
        lum_diff = abs(mean_lum - 135.0)
        base_lum_score = max(0.0, 100.0 - (lum_diff ** 1.25) * 0.45)

        # 2. 高光死白惩罚 (强光直射导致皮肤失去纹理)
        blown_ratio = float(np.mean(gray > 248))
        blowout_penalty = min(30.0, blown_ratio * 350.0)

        # 3. 死黑欠曝惩罚
        shadow_ratio = float(np.mean(gray < 25))
        shadow_penalty = min(20.0, shadow_ratio * 150.0)

        # 4. 面部骨相立体反差 (标准方差 15~55 呈现通透柔光与立体骨相)
        if 15.0 <= std_lum <= 55.0:
            contrast_score = 100.0 - abs(std_lum - 35.0) * 0.5
        elif std_lum < 15.0:
            contrast_score = max(50.0, 100.0 - (15.0 - std_lum) * 1.5)
        else:
            contrast_score = max(40.0, 90.0 - (std_lum - 55.0) * 1.5)

        total_lighting = base_lum_score * 0.60 + contrast_score * 0.40 - blowout_penalty - shadow_penalty
        return float(np.clip(total_lighting, 10.0, 100.0))

    def _eval_single_eye(
        self,
        img: np.ndarray,
        center: np.ndarray,
        interocular: float,
        max_w: int,
        max_h: int,
        is_profile: bool = False,
    ) -> Tuple[float, float]:
        """计算单只眼睛的锐度与开闭度 (结合巩膜眼白对比度与瞳孔长宽比)"""
        cx, cy = int(center[0]), int(center[1])
        bw = int(max(interocular * 0.22, 16))
        bh = int(max(interocular * 0.16, 12))
        x1 = max(0, cx - bw)
        y1 = max(0, cy - bh)
        x2 = min(max_w, cx + bw)
        y2 = min(max_h, cy + bh)

        if x2 <= x1 or y2 <= y1:
            return 0.0, 0.5

        patch = img[y1:y2, x1:x2]
        if patch is None or patch.size == 0:
            return 0.0, 0.5

        gray_patch = cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY)
        ph, pw = gray_patch.shape
        if ph < 6 or pw < 6:
            return 0.0, 0.5

        # 1. 锐度：眼部拉普拉斯方差 (抗噪点预滤波)
        sharpness = self._noise_resilient_laplacian_var(gray_patch)

        # 2. 巩膜-虹膜-巩膜 (Sclera-Iris-Sclera) 凹陷对比度 (白-黑-白特征)
        # 睁开的人眼，水平中心切片必定呈现两端为较亮的巩膜眼白、中间为较暗的虹膜
        mid_strip = gray_patch[int(ph * 0.25) : int(ph * 0.75), :]
        if mid_strip.size > 0:
            col_means = np.mean(mid_strip, axis=0)
            c_center = len(col_means) // 2
            delta_x = max(2, int(pw * 0.15))
            iris_min = float(np.min(col_means[max(0, c_center - delta_x) : min(pw, c_center + delta_x + 1)]))
            left_max = float(np.max(col_means[:max(1, c_center - delta_x)]))
            right_max = float(np.max(col_means[min(pw - 1, c_center + delta_x):]))
            l_diff = max(0.0, left_max - iris_min)
            r_diff = max(0.0, right_max - iris_min)
            # 侧脸视角下的眼球拓扑凸起度检查 (Prominence Check)：
            # 睁眼时，在瞳孔与外侧眼角之间必定存在局部的巩膜高光波峰；
            # 闭眼时，上下眼睑贴合，仅呈现从外侧皮肤到睫毛缝隙的单调下凹，无局部巩膜凸起。
            prominences = []
            n_col = len(col_means)
            for i in range(2, n_col - 2):
                if col_means[i] > col_means[i-1] and col_means[i] > col_means[i+1]:
                    l_m = np.min(col_means[:i])
                    r_m = np.min(col_means[i+1:])
                    p = col_means[i] - max(l_m, r_m)
                    if p > 3.0:
                        prominences.append(p)
            max_prom = float(max(prominences)) if prominences else 0.0

            if is_profile:
                # 侧脸视角下，内侧巩膜常被鼻梁遮挡；
                # 必须首先确保存在真实深色瞳孔 (iris_min < 70.0，杜绝纯皮肤采样)；
                # 且具备真实内部巩膜波峰 (max_prom >= 8.0) 或单侧超大阶跃反差 (max >= 100.0, 如人造测试卡)，
                # 彻底杜绝将面部暖色皮肤到睫毛缝的单调平滑下凹误判为巩膜眼白
                if iris_min < 70.0 and (max_prom >= 8.0 or max(l_diff, r_diff) >= 100.0):
                    sclera_depth = max(l_diff, r_diff)
                else:
                    sclera_depth = 0.0
            else:
                sclera_depth = min(l_diff, r_diff)
        else:
            sclera_depth = 0.0
            l_diff, r_diff = 0.0, 0.0

        # 巩膜眼白凹陷打分：必须有明确的眼白包围瞳孔 (差值 >= 6.0 才有眼白)
        sclera_score = float(np.clip((sclera_depth - 6.0) / 20.0, 0.0, 1.0))
        # 针对正脸/半侧脸在自然受光下单侧存在鼻梁/侧光阴影的保护：单侧高反差眼白时给予适度巩膜分，避免误判闭眼
        if not is_profile and sclera_score < 0.35 and max(l_diff, r_diff) >= 12.0:
            sclera_score = max(sclera_score, float(np.clip((max(l_diff, r_diff) - 12.0) / 25.0 * 0.30 + 0.35, 0.35, 0.65)))

        # 3. 瞳孔/虹膜连通域纵横比 (睁眼接近圆形/椭圆，闭眼为扁平细条)
        t = np.percentile(gray_patch, 25)
        dark_mask = (gray_patch < t).astype(np.uint8)
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
        dark_mask = cv2.morphologyEx(dark_mask, cv2.MORPH_CLOSE, kernel)
        contours, _ = cv2.findContours(dark_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        max_h, max_w = 0, 0
        for c in contours:
            bx, by, cw, ch = cv2.boundingRect(c)
            if cw * ch > max_w * max_h:
                max_w, max_h = cw, ch
        aspect = max_h / (max_w + 1e-5)
        width_ratio = max_w / (pw + 1e-5)

        # 细长横条 (闭眼睫毛横缝)：横贯几乎整个眼眶 (width_ratio > 0.70) 且纵横比极扁 (aspect < 0.35)
        if width_ratio > 0.70 and aspect < 0.35:
            aspect_score = 0.0
        else:
            aspect_score = float(np.clip((aspect - 0.28) / 0.25, 0.0, 1.0))

        # 4. 巩膜眼白与瞳孔形态加权：
        # 真实闭眼特征：细长横缝 (width_ratio > 0.70 且 aspect < 0.30)
        if width_ratio > 0.70 and aspect < 0.30:
            open_metric = float(aspect_score * 0.30 + sclera_score * 0.20)
        elif sclera_score <= 0.05:
            # 缺乏真实巩膜眼白 (闭眼或严重阴影)，严格限制开合度上限，确保触发闭眼淘汰
            open_metric = float(sclera_score * 0.50 + aspect_score * 0.20)
        else:
            open_metric = float(sclera_score * 0.60 + aspect_score * 0.40)

        return sharpness, float(np.clip(open_metric, 0.0, 1.0))

    def _estimate_head_pose(self, landmarks: np.ndarray, img_w: int, img_h: int) -> Tuple[float, float, float]:
        """使用 5 点 PnP 算法估计头部旋转姿态角 (Yaw, Pitch, Roll)"""
        focal_length = img_w
        cam_matrix = np.array([
            [focal_length, 0, img_w / 2.0],
            [0, focal_length, img_h / 2.0],
            [0, 0, 1.0]
        ], dtype=np.float64)
        dist_coeffs = np.zeros((4, 1), dtype=np.float64)

        img_pts = landmarks.astype(np.float64)

        try:
            ok, rvec, _ = cv2.solvePnP(
                self._MODEL_POINTS_3D,
                img_pts,
                cam_matrix,
                dist_coeffs,
                flags=cv2.SOLVEPNP_SQPNP
            )
            if not ok:
                return 0.0, 0.0, 0.0

            rot_mat, _ = cv2.Rodrigues(rvec)
            proj_matrix = np.hstack((rot_mat, np.zeros((3, 1))))
            _, _, _, _, _, _, euler = cv2.decomposeProjectionMatrix(proj_matrix)
            pitch, yaw, roll = [float(a[0]) for a in euler]
            return yaw, pitch, roll
        except Exception:
            return 0.0, 0.0, 0.0
