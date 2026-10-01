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
        score_threshold: float = 0.35,
        nms_threshold: float = 0.3,
        sharpness_threshold: float = 25.0,
        blink_threshold: float = 0.35,
    ):
        """
        :param model_path: YuNet ONNX 模型路径
        :param score_threshold: 人脸置信度阈值 (调整至 0.35，提升全身小人脸召回率)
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
                    temp_dir = Path(tempfile.gettempdir()) / "glint_models"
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

    def analyze_image(self, item: ImageItem) -> ImageItem:
        """
        全流程分析单张照片的主体人脸质量与画质，并将结果回填至 item。
        包含四向自动旋转人脸自适应识别，彻底解决相机竖拍横置漏检问题。
        """
        img = ImageIO.read_cv2(item.jpg_path)
        if img is None:
            item.is_vetoed = True
            item.veto_reason = "无法读取图像文件"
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

        # 四向自适应人脸直立化：如果在当前方向未检出人脸，依次在 90°(顺)、270°(逆)、180° 尝试检测
        if not faces:
            rotations = [
                (90, cv2.ROTATE_90_CLOCKWISE),
                (270, cv2.ROTATE_90_COUNTERCLOCKWISE),
                (180, cv2.ROTATE_180),
            ]
            for angle, rot_code in rotations:
                test_small = cv2.rotate(small_img, rot_code)
                th, tw = test_small.shape[:2]
                test_faces = self._detect_faces(test_small, tw, th, scale)
                if test_faces:
                    faces = test_faces
                    best_angle = angle
                    # 将高清原图同步旋转为真身直立朝向
                    img = cv2.rotate(img, rot_code)
                    break

        item.rotation_angle = best_angle
        item.faces = faces

        if not faces:
            # 单人写真未检测到人脸时，做全局锐度托底
            gray = cv2.cvtColor(small_img, cv2.COLOR_BGR2GRAY)
            global_sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
            if global_sharpness < self.sharpness_threshold * 0.5:
                item.is_vetoed = True
                item.veto_reason = "未检测到人脸且全图严重模糊"
            item.primary_face = None
            return item

        # 2. 选取主体人脸：优先挑选正脸，若全为背影则选取主体背影
        for f in faces:
            if self._check_is_back_view(img, f):
                f.is_back_view = True

        frontal_faces = [f for f in faces if not f.is_back_view]
        if frontal_faces:
            primary = max(frontal_faces, key=lambda f: (f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1]))
        else:
            primary = max(faces, key=lambda f: (f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1]))
        
        # 挂载 5 个关键点坐标供特写控件高倍率放大
        raw_landmarks = getattr(primary, "_landmarks", None)
        if raw_landmarks is not None:
            primary.landmarks = raw_landmarks.tolist()

        item.primary_face = primary

        # 3. 提取主体人脸或背影详细指标
        self._evaluate_face_details(img, primary)
        if primary.is_back_view:
            item.is_back_view = True

        # 4. 双层漏斗硬门槛检票 (背影人像豁免闭眼淘汰，仅检验主体焦点)
        if not primary.is_back_view:
            if primary.is_blinking and not primary.is_smiling_eye:
                item.is_vetoed = True
                item.veto_reason = "闭眼或眨眼中途"
            elif primary.is_defocused:
                item.is_vetoed = True
                item.veto_reason = "眼部焦点脱焦模糊"
        else:
            if primary.is_defocused:
                item.is_vetoed = True
                item.veto_reason = "主体发丝严重脱焦"

        return item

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

        # 低置信度候选框：若大量深色毛发且极少皮肤，或五官几何坍缩，或姿态角过大，判定为背影
        if face.confidence < 0.55:
            if dark_ratio > 0.50 and skin_ratio < 0.18:
                return True
            if geom_ratio < 0.30 or abs(face.yaw) > 50.0:
                return True
        else:
            if dark_ratio > 0.70 and skin_ratio < 0.08:
                return True

        return False

    def _evaluate_face_details(self, orig_img: np.ndarray, face: FaceMetric):
        """对主体人脸进行眼睛开合度、焦点锐度、姿态角与微笑微表情分析；对背影模式进行发丝与主体锐度分析"""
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

            # 计算主体发丝/头部轮廓区域的高频拉普拉斯锐度
            x1, y1, x2, y2 = face.bbox
            crop = orig_img[max(0, y1):min(h, y2), max(0, x1):min(w, x2)]
            if crop.size > 0:
                gray_crop = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
                face.sharpness = float(cv2.Laplacian(gray_crop, cv2.CV_64F).var())
            else:
                face.sharpness = 0.0
            face.is_defocused = face.sharpness < (self.sharpness_threshold * 0.5)
            return

        # 两眼瞳孔距离
        interocular = float(np.linalg.norm(l_eye - r_eye))
        if interocular < 5.0:
            return

        # 1. 眼睛区域裁剪与清晰度/开合度计算
        r_sharpness, r_open = self._eval_single_eye(orig_img, r_eye, interocular, w, h)
        l_sharpness, l_open = self._eval_single_eye(orig_img, l_eye, interocular, w, h)

        # 眼部清晰度取较清晰的一只眼 (考虑侧脸光圈景深)
        face.sharpness = max(r_sharpness, l_sharpness)

        # 双眼主从眼融合策略 (针对微侧脸、发丝碎发与侧逆光进行生理学自适应)
        max_open = max(r_open, l_open)
        min_open = min(r_open, l_open)

        # 1. 真实眨眼判定：人类生理性眨眼必定是双眼同时闭合 (max_open < 0.40 且 min_open < 0.28)
        # 若其中一只眼已经充分睁开 (max_open >= 0.55)，说明眼神坚定，绝非眨眼 (另一眼为侧脸透视或碎发阴影)
        if max_open >= 0.55:
            face.is_blinking = False
            # 综合睁眼度以受光主眼为主 (权重 70%)，兼顾从眼
            face.eye_openness = float(0.70 * max_open + 0.30 * min_open)
        else:
            face.eye_openness = float(0.50 * max_open + 0.50 * min_open)
            face.is_blinking = (max_open < 0.40 and min_open < 0.28) or (face.eye_openness < self.blink_threshold)

        # 2. 嘴角上扬与笑容指数 (Smile Intensity)
        mouth_width = float(np.linalg.norm(l_mouth - r_mouth))
        mouth_ratio = mouth_width / max(interocular, 1e-4)

        # 嘴角向上相对鼻尖的距离投影
        mouth_center_y = (r_mouth[1] + l_mouth[1]) * 0.5
        mouth_lift = (nose[1] - mouth_center_y) / max(interocular, 1e-4)
        
        # 归一化笑容打分 (0.0 ~ 1.0)
        raw_smile = (mouth_ratio - 0.65) * 2.2 + (mouth_lift + 0.6) * 1.5
        face.smile_score = float(np.clip(raw_smile, 0.0, 1.0))

        # 3. 杜氏微笑 (Duchenne Smile) 月牙笑眼保护机制
        # 摄影人类审美核心：开怀大笑时眼睛眯成弯月，绝不能判定为失误闭眼！
        is_smile = face.smile_score >= 0.45
        is_squinted_smile = max_open >= 0.20 or face.eye_openness >= 0.15

        if is_smile and is_squinted_smile:
            face.is_smiling_eye = True
            face.is_blinking = False

        face.is_defocused = face.sharpness < self.sharpness_threshold

    def _eval_single_eye(
        self,
        img: np.ndarray,
        center: np.ndarray,
        interocular: float,
        max_w: int,
        max_h: int
    ) -> Tuple[float, float]:
        """计算单只眼睛的锐度与开闭度 (融合巩膜波谷凹陷与瞳孔宽高比)"""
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
        gray_patch = cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY)
        ph, pw = gray_patch.shape
        if ph < 6 or pw < 6:
            return 0.0, 0.5

        # 1. 锐度：眼部拉普拉斯方差
        sharpness = float(cv2.Laplacian(gray_patch, cv2.CV_64F).var())

        # 2. 巩膜-虹膜-巩膜 (Sclera-Iris-Sclera) 凹陷对比度 (白-黑-白特征)
        mid_strip = gray_patch[int(ph * 0.25) : int(ph * 0.75), :]
        if mid_strip.size > 0:
            col_means = np.mean(mid_strip, axis=0)
            c_center = len(col_means) // 2
            delta_x = max(2, int(pw * 0.15))
            iris_min = float(np.min(col_means[max(0, c_center - delta_x) : min(pw, c_center + delta_x + 1)]))
            left_max = float(np.max(col_means[:max(1, c_center - delta_x)]))
            right_max = float(np.max(col_means[min(pw - 1, c_center + delta_x):]))
            sclera_depth = min(left_max - iris_min, right_max - iris_min)
        else:
            sclera_depth = 10.0

        # 3. 暗部瞳孔连通域纵横比 (睁眼接近圆形/椭圆，闭眼为扁平细线)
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

        # 4. 垂直梯度跳变能量
        gy = float(np.mean(np.abs(cv2.Sobel(gray_patch, cv2.CV_64F, 0, 1, ksize=3))))

        # 综合量化睁眼度 (0.0 ~ 1.0)
        sclera_score = np.clip((sclera_depth - 4.0) / 10.0, 0.0, 1.0)
        aspect_score = np.clip((aspect - 0.20) / 0.18, 0.0, 1.0)
        grad_score = np.clip((gy - 10.0) / 14.0, 0.0, 1.0)

        open_metric = sclera_score * 0.45 + aspect_score * 0.40 + grad_score * 0.15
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
