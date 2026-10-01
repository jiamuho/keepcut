"""
单元测试：照片分流归档与一键撤销机制
"""

import tempfile
from pathlib import Path
from PIL import Image
import pytest

from core.data_models import ImageItem
from core.dispatcher import PhotoDispatcher, DispatchMode


def test_dispatcher_move_and_undo():
    """测试将选中图片及 RAW 联动移入 _精选 并原路撤回还原"""
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)

        # 准备两组测试图片
        # 1. 选中的图片 + 配对松下 RW2
        jpg_1 = root / "DSC01.jpg"
        raw_1 = root / "DSC01.rw2"
        Image.new("RGB", (32, 32)).save(jpg_1)
        raw_1.write_bytes(b"MOCK_RW2_RAW")

        item_selected = ImageItem(stem="DSC01", jpg_path=jpg_1, raw_path=raw_1, is_selected=True)

        # 2. 未选中的图片 + 配对尼康 NEF
        jpg_2 = root / "DSC02.jpg"
        raw_2 = root / "DSC02.nef"
        Image.new("RGB", (32, 32)).save(jpg_2)
        raw_2.write_bytes(b"MOCK_NEF_RAW")

        item_unselected = ImageItem(stem="DSC02", jpg_path=jpg_2, raw_path=raw_2, is_selected=False)

        # 执行分流归档 (移动模式)
        jpg_cnt, raw_cnt, dest_dir = PhotoDispatcher.dispatch(
            [item_selected, item_unselected],
            target_dir=root,
            mode=DispatchMode.MOVE
        )

        assert jpg_cnt == 1
        assert raw_cnt == 1
        assert dest_dir.name == "_精选"

        # 验证被选中的文件已被移动到 _精选
        assert (dest_dir / "DSC01.jpg").exists()
        assert (dest_dir / "DSC01.rw2").exists()
        assert not jpg_1.exists()
        assert not raw_1.exists()

        # 验证未被选中的文件依然安好在原处
        assert jpg_2.exists()
        assert raw_2.exists()

        # 验证清单文件存在
        manifest = dest_dir / ".glint_undo_manifest.json"
        assert manifest.exists()

        # 执行一键撤销 (Undo)
        rest_jpg, rest_raw = PhotoDispatcher.undo(dest_dir)
        assert rest_jpg == 1
        assert rest_raw == 1

        # 验证原文件全部还原
        assert jpg_1.exists()
        assert raw_1.exists()
        assert not (dest_dir / "DSC01.jpg").exists()
        assert not (dest_dir / "DSC01.rw2").exists()
        assert not manifest.exists()
