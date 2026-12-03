"""
Adobe XMP Sidecar 无损导出引擎 (Lightroom Classic / Capture One Standard Sidecar Exporter)
在不复制、不移动、不修改任何原片的前提下，为精选与排除照片写入标准 .xmp 元数据文件：
- 精选 (Pick): xmp:Rating="5", xmp:Label="Green", xmpDM:pick="1"
- 排除/缺陷 (Reject): xmp:Rating="1", xmp:Label="Red", xmpDM:pick="-1"
支持保留已有 .xmp 中的调色/裁切参数，仅原子更新评级与旗标属性。
"""

import os
import re
import tempfile
from pathlib import Path
from typing import Callable, List, Optional, Tuple

from core.data_models import ImageItem

_XMP_TEMPLATE = """<?xpacket begin="\ufeff" id="W5M0MpCehiHzreSzNTczkc9d"?>
<x:xmpmeta xmlns:x="adobe:ns:meta/" x:xmptk="KeepCut XMP Exporter">
 <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
  <rdf:Description rdf:about=""
    xmlns:xmp="http://ns.adobe.com/xap/1.0/"
    xmlns:xmpDM="http://ns.adobe.com/xmp/1.0/DynamicMedia/"
    xmp:Rating="{rating}"
    xmp:Label="{label}"
    xmpDM:pick="{pick}"/>
 </rdf:RDF>
</x:xmpmeta>
<?xpacket end="w"?>
"""


class XmpExporter:
    """标准 Adobe XMP Sidecar 无损导出器"""

    @staticmethod
    def sidecar_path_for(item: ImageItem) -> Path:
        """优先紧邻配对 RAW 写入同名 .xmp，无 RAW 时紧邻 JPG 写入"""
        base = item.raw_path if (item.raw_path and item.raw_path.exists()) else item.jpg_path
        return base.with_suffix(".xmp")

    @staticmethod
    def _merge_xmp_content(existing: str, rating: int, label: str, pick: int) -> str:
        """若已有 .xmp 文件，保留其原有调色/元数据，仅更新 Rating/Label/pick 属性"""
        if "<rdf:Description" not in existing:
            return _XMP_TEMPLATE.format(rating=rating, label=label, pick=pick)

        updated = existing
        attr_updates = [
            ("xmp:Rating", str(rating), 'xmlns:xmp="http://ns.adobe.com/xap/1.0/"'),
            ("xmp:Label", label, 'xmlns:xmp="http://ns.adobe.com/xap/1.0/"'),
            ("xmpDM:pick", str(pick), 'xmlns:xmpDM="http://ns.adobe.com/xmp/1.0/DynamicMedia/"'),
        ]
        for attr, val, ns_decl in attr_updates:
            pattern = re.compile(rf'{re.escape(attr)}="[^"]*"')
            if pattern.search(updated):
                updated = pattern.sub(f'{attr}="{val}"', updated, count=1)
            else:
                inject = f'\n    {attr}="{val}"'
                if ns_decl not in updated:
                    inject = f"\n    {ns_decl}" + inject
                updated = updated.replace("<rdf:Description", f"<rdf:Description{inject}", 1)
        return updated

    @classmethod
    def write_sidecar(cls, xmp_path: Path, rating: int, label: str, pick: int):
        """原子写入 .xmp 文件，确保写入中断绝不损坏原有元数据"""
        if xmp_path.exists():
            try:
                existing = xmp_path.read_text(encoding="utf-8")
                content = cls._merge_xmp_content(existing, rating, label, pick)
            except Exception:
                content = _XMP_TEMPLATE.format(rating=rating, label=label, pick=pick)
        else:
            content = _XMP_TEMPLATE.format(rating=rating, label=label, pick=pick)

        xmp_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=xmp_path.parent,
                prefix=xmp_path.stem[:16], suffix=".tmp", delete=False
            ) as tf:
                tmp_path = Path(tf.name)
                tf.write(content)
            os.replace(tmp_path, xmp_path)
        finally:
            if tmp_path is not None and tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass

    @classmethod
    def export_sidecars(
        cls,
        items: List[ImageItem],
        include_rejects: bool = True,
        progress_callback: Optional[Callable[[int, int, str], None]] = None,
    ) -> Tuple[int, int]:
        """
        批量写入 XMP Sidecar 文件。
        :return: (精选写入数量, 排除/缺陷写入数量)
        """
        targets: List[Tuple[ImageItem, int, str, int]] = []
        for it in items:
            if it.is_selected:
                targets.append((it, 5, "Green", 1))
            elif include_rejects and (getattr(it, "user_excluded", False) or it.is_vetoed):
                targets.append((it, 1, "Red", -1))

        picks_written = 0
        rejects_written = 0
        total = len(targets)

        for idx, (it, rating, label, pick) in enumerate(targets, start=1):
            xmp_path = cls.sidecar_path_for(it)
            cls.write_sidecar(xmp_path, rating=rating, label=label, pick=pick)
            if pick == 1:
                picks_written += 1
            else:
                rejects_written += 1
            if progress_callback is not None:
                try:
                    progress_callback(idx, total, it.stem)
                except Exception:
                    pass

        return picks_written, rejects_written
