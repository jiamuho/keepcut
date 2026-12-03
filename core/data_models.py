"""
核心数据结构定义 (Data Models)
用于全流程传递照片元数据、质检分值、连拍分组以及偏好学习特征
"""

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional, List, Dict, Any


@dataclass
class ExifMetadata:
    """EXIF拍摄元数据"""
    capture_time: Optional[datetime] = None
    subsecond: int = 0  # 毫秒/微秒部分
    camera_make: str = ""
    camera_model: str = ""
    lens_model: str = ""
    iso: Optional[int] = None
    focal_length: Optional[float] = None
    exposure_time: Optional[str] = None  # e.g., "1/500"
    f_number: Optional[float] = None  # e.g., 1.8


@dataclass
class FaceMetric:
    """单张照片中主体人脸的质量指标"""
    bbox: List[int] = field(default_factory=list)  # [x1, y1, x2, y2]
    confidence: float = 0.0
    eye_openness: float = 1.0  # 0.0 ~ 1.0, 越接近 1 眼睛睁得越开
    is_blinking: bool = False  # 是否判定为闭眼/半闭眼
    is_smiling_eye: bool = False  # 是否为灵动月牙笑眼 (杜氏微笑豁免闭眼淘汰)
    sharpness: float = 0.0  # 瞳孔/睫毛核心区拉普拉斯高频梯度
    is_defocused: bool = False  # 是否判定为失焦/脱焦
    smile_score: float = 0.0  # 笑容强度 (0.0 ~ 1.0)
    expression_naturalness: float = 0.5  # 神态自然度 (0.0=怪表情/讲话崩坏, 0.5=沉静中性, 1.0=神态舒展自然)
    yaw: float = 0.0  # 左右偏航角
    pitch: float = 0.0  # 上下俯仰角
    roll: float = 0.0  # 平面旋转角
    landmarks: List[List[float]] = field(default_factory=list)  # 5 关键点坐标 [[x,y],...]
    is_back_view: bool = False  # 是否为氛围背影/侧背影 (无正脸五官，豁免闭眼/表情质检)
    lighting_score: float = 75.0  # 面部光影与曝光质感评分 (0.0 ~ 100.0)
    role: str = "unconfirmed"  # subject / group_member / background / unconfirmed
    verified: bool = False


@dataclass
class ImageItem:
    """单张图片实体，承载JPG路径、同名RAW路径、分析状态及打分结果"""
    stem: str  # 主文件名，如 "DSC08921"
    jpg_path: Path  # 必需的 JPG 文件路径
    raw_path: Optional[Path] = None  # 可选的配对 RAW 文件路径
    file_size_bytes: int = 0
    exif: ExifMetadata = field(default_factory=ExifMetadata)
    
    # 视觉特征与感知哈希
    dhash: Optional[str] = None
    embedding: Optional[List[float]] = None
    
    # 人脸与画质指标
    faces: List[FaceMetric] = field(default_factory=list)
    primary_face: Optional[FaceMetric] = None
    is_back_view: bool = False  # 是否为氛围背影/未检出正脸氛围照
    is_group_photo: bool = False  # 是否为多人合影 (≥2张有效前景人脸)
    
    # 全局美学与综合评分
    global_sharpness: float = 0.0  # 全图拉普拉斯方差清晰度
    aesthetic_score: float = 0.0  # 1.0 ~ 10.0
    is_vetoed: bool = False  # 是否被硬门槛一票否决 (脱焦/闭眼)
    veto_reason: str = ""  # 否决原因 (如: "闭眼", "人脸脱焦")
    final_score: float = 0.0  # 最终综合得分
    
    # 状态与所属组
    group_id: str = ""  # 所属连拍组 ID
    is_selected: bool = False  # 是否被选入精选
    is_manually_modified: bool = False  # 用户是否手动修改过选择状态
    rotation_angle: int = 0  # 自动直立旋转校正角度 (0, 90, 180, 270)
    # Technical evidence never becomes an aesthetic label or a manual override.
    quality_state: str = "unassessed"  # pass / review / failed
    quality_reasons: List[str] = field(default_factory=list)
    quality_evidence: Dict[str, Any] = field(default_factory=dict)
    content_id: str = ""
    user_preferred: bool = False
    user_accepted: bool = False
    user_rejected: bool = False
    user_review_required: bool = False
    manual_choice: Optional[bool] = None
    manual_choice_order: int = 0
    preferred_over: List[str] = field(default_factory=list)
    user_excluded: bool = False  # Interactive exclusion, distinct from imported judgments.
    feedback_origin: str = "none"
    has_imported_feedback: bool = False
    display_size: List[int] = field(default_factory=list)  # upright width, height


@dataclass
class BurstGroup:
    """连拍动作分组"""
    group_id: str
    items: List[ImageItem] = field(default_factory=list)
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    best_item: Optional[ImageItem] = None  # 算法推荐的第一名
    
    @property
    def count(self) -> int:
        return len(self.items)

    @property
    def selected_items(self) -> List[ImageItem]:
        return [it for it in self.items if it.is_selected]
