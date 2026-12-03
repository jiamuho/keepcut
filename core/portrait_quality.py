"""Local, evidence-based portrait checks. These checks do not predict beauty.

Models are reused for an analysis run. Ambiguity is review, never a defect label.
Coordinates always refer to the upright full-resolution image.
"""
import hashlib
import importlib.metadata
import json
import math
import os
from pathlib import Path
import tempfile
import time

import cv2
import numpy as np

from learner.photo_feedback import content_id
from utils.app_paths import data_dir

MODEL_DIR = Path(__file__).resolve().parents[1] / 'assets/models/portrait'
EYES = {'right': [33, 160, 158, 133, 153, 144], 'left': [362, 385, 387, 263, 373, 380]}
CONFIG = {'focus_pass': .017, 'focus_weak': .009, 'gradient_pass': 1.8,
          'ear_suspect': .16, 'blink_suspect': .23, 'max_retry_rois': 5}
QUALITY_VERSION = 'portrait-2-selfie-multiclass'


def review(reason, **evidence):
    return {'state': 'review', 'reasons': [reason], 'evidence': evidence, 'verified': False}


def square_box(bbox, factor, shape):
    x1, y1, x2, y2 = bbox
    cx, cy = (x1+x2)/2, (y1+y2)/2
    side = max(x2-x1, y2-y1)*factor
    h, w = shape[:2]
    return [max(0, int(cx-side/2)), max(0, int(cy-side/2)),
            min(w, int(cx+side/2)), min(h, int(cy+side/2))]


def subject_error(points, bbox):
    """Reject another person detected in the subject crop."""
    low, high = points.min(0), points.max(0)
    target = np.array([(bbox[0]+bbox[2])/2, (bbox[1]+bbox[3])/2])
    side = max(bbox[2]-bbox[0], bbox[3]-bbox[1], 1)
    distance = float(np.linalg.norm((low+high)/2-target)/side)
    ratio = float(max(high-low)/side)
    return distance if .35 <= ratio <= 2.5 else float('inf')


def eye_geometry(rgb, points, indices):
    p = points[indices]
    width = float(np.linalg.norm(p[0]-p[3]))
    ear = float((np.linalg.norm(p[1]-p[5])+np.linalg.norm(p[2]-p[4]))/(2*max(width, 1e-6)))
    x, y, w, h = cv2.boundingRect(p.astype(np.float32))
    pad = max(3, int(w*.18))
    patch = rgb[max(0, y-pad):min(rgb.shape[0], y+h+pad), max(0, x-pad):min(rgb.shape[1], x+w+pad)]
    if not patch.size:
        return {'ear': ear, 'width': width, 'q': 0., 'gradient': 0., 'native_lap': 0.}
    gray = cv2.cvtColor(patch, cv2.COLOR_RGB2GRAY)
    native = float(cv2.Laplacian(cv2.GaussianBlur(gray, (3, 3), .8), cv2.CV_64F).var())
    small = cv2.resize(gray, (96, 48), interpolation=cv2.INTER_AREA if w > 96 else cv2.INTER_LINEAR)
    g = cv2.GaussianBlur(small, (3, 3), .7)
    contrast = max(float(g.std()), 5.)
    lap = float(cv2.Laplacian(g, cv2.CV_64F).var())
    gx = cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3)
    return {'ear': ear, 'width': width, 'q': lap/max(100., contrast**2),
            'gradient': float(np.mean(gx*gx+gy*gy))/contrast**2, 'native_lap': native}


def visible_eyes(eyes, yaw):
    near = max(eyes, key=lambda s: eyes[s]['width'])
    far = 'left' if near == 'right' else 'right'
    return [near] if abs(yaw) > 45 or eyes[far]['width']/max(eyes[near]['width'], 1) < .55 else ['left', 'right']


def evidence_reasons(eyes, visible, semantic):
    """Independent pixel/geometry/occlusion gates; model outputs are not calibrated probabilities."""
    reasons = []
    for side in visible:
        eye, seg = eyes[side], semantic.get('eyes', {}).get(side)
        if not seg:
            reasons.append('缺少可见眼部像素证据')
            continue
        if semantic.get('backend') == 'selfie_multiclass':
            # This model distinguishes hair/face/accessories, not open eyes.
            # Never reinterpret a face-skin score as evidence of an open eye.
            if seg['hair_ratio'] > .5 and seg['hair_probability'] > .4:
                reasons.append('头发覆盖可见眼部，眼睛状态待复核')
            if seg['accessory_ratio'] > .3 and seg['face_probability'] < .5:
                reasons.append('眼部遮挡或配饰影响眼睛判断')
            if seg['face_probability'] < .2:
                reasons.append('可见眼部区域的主体像素不足')
        else:
            if seg['hair_ratio'] > .5 and seg['hair_probability'] > .4 and seg['eye_probability'] < .2:
                reasons.append('头发覆盖可见眼部，眼睛状态待复核')
            if seg['glasses_ratio'] > .3 and seg['eye_probability'] < .15:
                reasons.append('眼镜遮挡影响眼睛判断')
        if eye['closed_median'] > .8 and eye['ear'] < .20:
            reasons.append('眼部像素与眼睑结构提示闭合，需区分眨眼与有意闭眼')
        elif eye['closed_median'] > .9:
            reasons.append('眼部像素与眼睑结构结论冲突')
        uncertain_region = seg.get('eye_probability', seg.get('face_probability', 0)) < .25
        if eye['closed_std'] > .35 and eye['closed_range'] > .8 and (eye['ear'] < .20 or uncertain_region):
            reasons.append('眼睛判断对裁切变化敏感')
    if semantic.get('skin_ratio', 1) < .15 and semantic.get('cloth_ratio', 0) > .35:
        reasons.append('疑似衣物纹理误检为人脸')
    return reasons


class PortraitQuality:
    def __init__(self, model_dir=MODEL_DIR, cache_dir=None):
        self.model_dir = Path(model_dir)
        self.cache_dir = Path(cache_dir) if cache_dir else data_dir() / 'quality_cache'
        self.landmarker = self.classifier = self.parser = None
        self.error = None
        self._model_bytes = {}
        self.stats = {'checked': 0, 'cache_hits': 0, 'inference_seconds': 0.}
        manifest = json.loads((MODEL_DIR / 'manifest.json').read_text(encoding='utf-8'))
        self.manifest = manifest
        deps = {}
        for package in ('mediapipe', 'onnxruntime', 'onnxruntime-directml', 'opencv-contrib-python', 'numpy'):
            try:
                deps[package] = importlib.metadata.version(package)
            except importlib.metadata.PackageNotFoundError:
                deps[package] = 'missing'
        # Source and configuration changes invalidate all earlier decisions.
        self.version = hashlib.sha256(json.dumps([QUALITY_VERSION, CONFIG, manifest, deps], sort_keys=True).encode()).hexdigest()
        try:
            for name, spec in manifest.items():
                data = (self.model_dir / name).read_bytes()
                if len(data) != spec['size'] or hashlib.sha256(data).hexdigest() != spec['sha256']:
                    raise ValueError(f'{name} 校验失败')
                self._model_bytes[name] = data
        except (OSError, ValueError) as exc:
            self.error = f'质检模型未就绪：{exc}'

    def _initialize(self):
        if self.error or self.landmarker:
            return
        try:
            os.environ.setdefault('MPLBACKEND', 'Agg')
            import mediapipe as mp
            import onnxruntime as ort
            self.mp = mp
            options = mp.tasks.vision.FaceLandmarkerOptions(
                base_options=mp.tasks.BaseOptions(model_asset_buffer=self._model_bytes['face_landmarker.task']),
                running_mode=mp.tasks.vision.RunningMode.IMAGE, num_faces=3,
                min_face_detection_confidence=.4, min_face_presence_confidence=.5,
                output_face_blendshapes=True, output_facial_transformation_matrixes=True)
            self.landmarker = mp.tasks.vision.FaceLandmarker.create_from_options(options)
            options = ort.SessionOptions()
            options.intra_op_num_threads = 2
            options.inter_op_num_threads = 1
            self.classifier = ort.InferenceSession(self._model_bytes['open_closed_eye.onnx'], options, providers=['CPUExecutionProvider'])
            segment_options = mp.tasks.vision.ImageSegmenterOptions(
                base_options=mp.tasks.BaseOptions(model_asset_buffer=self._model_bytes['selfie_multiclass_256x256.tflite']),
                running_mode=mp.tasks.vision.RunningMode.IMAGE,
                output_category_mask=True, output_confidence_masks=True)
            self.parser = mp.tasks.vision.ImageSegmenter.create_from_options(segment_options)
            self._model_bytes.clear()
        except Exception as exc:
            self.error = f'质检模型初始化失败：{type(exc).__name__}: {exc}'
            self.close()

    def close(self):
        if self.landmarker:
            self.landmarker.close()
        if self.parser:
            self.parser.close()
        self.landmarker = self.classifier = self.parser = None

    def check(self, item, bgr, face):
        if self.error:
            return review(self.error, model_status='unavailable')
        key = hashlib.sha256(json.dumps([content_id(item), face.bbox, face.confidence, item.rotation_angle, self.version]).encode()).hexdigest()
        target = self.cache_dir / (key+'.json')
        try:
            result = json.loads(target.read_text(encoding='utf-8'))
            if (result['version'] == self.version and result['state'] in ('pass', 'review', 'failed')
                    and isinstance(result.get('verified'), bool) and isinstance(result.get('reasons'), list)
                    and isinstance(result.get('evidence'), dict)):
                self.stats['cache_hits'] += 1
                return result
        except (OSError, ValueError, KeyError, TypeError):
            pass
        self._initialize()
        if self.error:
            return review(self.error, model_status='unavailable')
        started = time.perf_counter()
        try:
            rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
            result = self._evaluate(rgb, face)
        except Exception as exc:
            return review(f'局部质检未完成：{type(exc).__name__}', error=str(exc))
        elapsed = time.perf_counter()-started
        result['version'] = self.version
        result['evidence']['seconds'] = round(elapsed, 4)
        self.stats['checked'] += 1
        self.stats['inference_seconds'] += elapsed
        # Cache failures are harmless; do not discard a valid inference result.
        temporary = None
        try:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=self.cache_dir, delete=False) as stream:
                temporary = Path(stream.name)
                json.dump(result, stream, ensure_ascii=False)
            os.replace(temporary, target)
        except OSError:
            pass
        finally:
            if temporary and temporary.exists():
                temporary.unlink()
        return result

    def _detect(self, rgb, box, target, limit=1000):
        x1, y1, x2, y2 = box
        roi = rgb[y1:y2, x1:x2]
        if not roi.size:
            return None
        scale = min(1., limit/max(roi.shape[:2]))
        small = cv2.resize(roi, (max(1, int(roi.shape[1]*scale)), max(1, int(roi.shape[0]*scale)))) if scale < 1 else roi
        detected = self.landmarker.detect(self.mp.Image(image_format=self.mp.ImageFormat.SRGB, data=np.ascontiguousarray(small)))
        candidates = []
        for i, landmarks in enumerate(detected.face_landmarks):
            points = np.array([[p.x*(x2-x1)+x1, p.y*(y2-y1)+y1] for p in landmarks], dtype=np.float32)
            error = subject_error(points, target)
            if error <= .35:
                blend = {v.category_name: float(v.score) for v in detected.face_blendshapes[i]}
                angles = cv2.RQDecomp3x3(np.array(detected.facial_transformation_matrixes[i])[:3, :3])[0]
                candidates.append({'points': points, 'blend': blend, 'pose': dict(zip(('pitch', 'yaw', 'roll'), map(float, angles))), 'subject_error': error})
        return min(candidates, key=lambda v: v['subject_error']) if candidates else None

    def _classify(self, rgb, points, side):
        indices = EYES[side]
        eye = eye_geometry(rgb, points, indices)
        a, b = points[[indices[0], indices[3]]]
        center = (a+b)/2
        if a[0] > b[0]:
            a, b = b, a
        angle = math.degrees(math.atan2(float(b[1]-a[1]), float(b[0]-a[0])))
        predictions = []
        for factor in (1.5, 1.8, 2.1):
            size = max(12, int(round(eye['width']*factor)))
            crop = cv2.getRectSubPix(rgb, (size, size), tuple(map(float, center)))
            crop = cv2.warpAffine(crop, cv2.getRotationMatrix2D((size/2, size/2), angle, 1.), (size, size), borderMode=cv2.BORDER_REPLICATE)
            bgr = cv2.cvtColor(cv2.resize(crop, (32, 32), interpolation=cv2.INTER_AREA if size > 32 else cv2.INTER_LINEAR), cv2.COLOR_RGB2BGR)
            for patch in (bgr, bgr[:, ::-1]):
                tensor = np.ascontiguousarray(((patch.astype(np.float32)-127.)/255.).transpose(2, 0, 1)[None])
                predictions.append(float(self.classifier.run(None, {self.classifier.get_inputs()[0].name: tensor})[0].reshape(-1)[0]))
        eye.update(center=center.tolist(), closed_median=float(np.median(predictions)), closed_std=float(np.std(predictions)), closed_range=float(np.ptp(predictions)))
        return eye

    def _semantic(self, rgb, bbox, eyes):
        x1, y1, x2, y2 = bbox
        pad = int(max(x2-x1, y2-y1)*.18)
        h, w = rgb.shape[:2]
        x0, y0, xe, ye = max(0, x1-pad), max(0, y1-pad), min(w, x2+pad), min(h, y2+pad)
        crop = cv2.resize(rgb[y0:ye, x0:xe], (256, 256))
        result = self.parser.segment(self.mp.Image(image_format=self.mp.ImageFormat.SRGB, data=np.ascontiguousarray(crop)))
        mask = result.category_mask.numpy_view()
        probs = [m.numpy_view() for m in result.confidence_masks]
        yy, xx = np.mgrid[:256, :256]
        stats = {}
        for side, eye in eyes.items():
            cx, cy = (eye['center'][0]-x0)/(xe-x0)*256, (eye['center'][1]-y0)/(ye-y0)*256
            rx, ry = max(2., eye['width']*.55/(xe-x0)*256), max(1., eye['width']*.24/(ye-y0)*256)
            region = ((xx-cx)/rx)**2+((yy-cy)/ry)**2 <= 1
            if region.any():
                stats[side] = {'hair_ratio': float(np.mean(mask[region] == 1)),
                               'hair_probability': float(probs[1][region].mean()),
                               'face_probability': float(probs[3][region].mean()),
                               'accessory_ratio': float(np.mean(mask[region] == 5))}
        central = mask[60:200, 50:206]
        return {'backend': 'selfie_multiclass', 'eyes': stats,
                'skin_ratio': float(np.mean(central == 3)), 'cloth_ratio': float(np.mean(central == 4))}

    def _evaluate(self, rgb, face):
        first_box = square_box(face.bbox, 1.9, rgb.shape)
        first = self._detect(rgb, first_box, face.bbox)
        if first is None:
            first = self._detect(rgb, [0, 0, rgb.shape[1], rgb.shape[0]], face.bbox)
        if first is None:
            return review('未验证到同一主体的面部结构；可能是遮挡、背影或误检')
        points = first['points']
        bbox = [*np.maximum(points.min(0), 0).astype(int), *np.minimum(points.max(0), [rgb.shape[1], rgb.shape[0]]).astype(int)]
        bbox = list(map(int, bbox))
        initial = {side: eye_geometry(rgb, points, indices) for side, indices in EYES.items()}
        visible = visible_eyes(initial, first['pose']['yaw'])
        near = max(initial, key=lambda side: initial[side]['width'])
        focus = initial[near]
        reasons = []
        if face.confidence < .75 or focus['width'] < 16:
            reasons.append('主体定位或眼部像素不足')
        if focus['q'] < CONFIG['focus_weak'] and focus['gradient'] < CONFIG['gradient_pass']:
            reasons.append('眼部细节明显偏软，待原图确认焦点')
        elif focus['q'] < CONFIG['focus_pass'] or focus['gradient'] < CONFIG['gradient_pass']:
            reasons.append('眼部细节处于边界，建议比较同组原图')
        if any(initial[s]['ear'] < .16 and first['blend'].get('eyeBlink'+s.title(), 0) > .23 for s in visible):
            reasons.append('眼睑闭合或向下看，需确认拍摄意图')
        if any(initial[s]['ear'] > .85 for s in visible) or abs(first['pose']['pitch']) > 40:
            reasons.append('特殊角度下眼睑结构不可靠')
        base_reasons = list(reasons)
        x1, y1, x2, y2 = bbox
        pad = int(max(x2-x1, y2-y1)*.35)
        independent_box = [max(0, x1-pad), max(0, y1-pad), min(rgb.shape[1], x2+pad), min(rgb.shape[0], y2+pad)]
        second = self._detect(rgb, independent_box, bbox, limit=700)
        attempts = []
        retried = second is None
        if retried:
            boxes = [square_box(bbox, v, rgb.shape) for v in (1.5, 1.9, 2.5, 3.2)] + [first_box]
            for box in boxes[:CONFIG['max_retry_rois']]:
                found = self._detect(rgb, box, bbox, limit=700)
                if found:
                    found['eyes'] = {s: self._classify(rgb, found['points'], s) for s in EYES}
                    attempts.append(found)
            second = min(attempts, key=lambda v: v['subject_error']) if attempts else None
        eyes, semantic = {}, {}
        if second:
            eyes = second.get('eyes') or {s: self._classify(rgb, second['points'], s) for s in EYES}
            semantic = self._semantic(rgb, bbox, eyes)
            reasons.extend(evidence_reasons(eyes, visible, semantic))
            if retried:
                stable = not base_reasons and len(attempts) >= 2
                for side in visible:
                    values = [v['eyes'][side] for v in attempts]
                    if not values:
                        stable = False
                        continue
                    widths = [v['width'] for v in values]
                    centers = np.array([v['center'] for v in values])
                    seg = semantic['eyes'].get(side, {})
                    stable = stable and all(.20 <= v['ear'] <= .65 and v['closed_median'] < .10 and v['closed_std'] < .15 for v in values)
                    stable = stable and min(widths) >= 16 and max(widths)/min(widths) <= 1.15 and max(np.linalg.norm(centers-centers.mean(0), axis=1))/np.mean(widths) <= .25
                    stable = stable and seg.get('face_probability', 0) >= .5 and seg.get('hair_ratio', 1) < .4 and seg.get('hair_probability', 1) < .3 and seg.get('accessory_ratio', 1) < .3
                if not stable:
                    reasons.append('独立裁切定位不稳定，多尺度检查未能共同确认')
        else:
            reasons.append('同一主体在独立裁切中未稳定检出')
        verified = not (semantic.get('skin_ratio', 1) < .15 and semantic.get('cloth_ratio', 0) > .35)
        state = 'review' if reasons else 'pass'
        return {'state': state, 'verified': verified, 'reasons': list(dict.fromkeys(reasons)) or ['主体可见眼与局部细节通过检查'],
                'evidence': {'bbox': bbox, 'pose': first['pose'], 'visible_eyes': visible, 'focus': focus,
                             'initial_eyes': initial, 'eyes': eyes, 'semantic': semantic, 'retried': retried,
                             'successful_retries': len(attempts), 'model_status': 'verified_local'}}
