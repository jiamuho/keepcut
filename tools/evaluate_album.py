"""Run the production pipeline and write a reproducible local evidence report."""
import argparse
from collections import Counter
from dataclasses import asdict
import json
from pathlib import Path
import sys
import time
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.data_models import ImageItem
from core.face_analyzer import FaceAnalyzer
from core.exif_parser import ExifParser
from core.burst_cluster import BurstCluster
from core.ranker import PhotoRanker
from learner.photo_feedback import PhotoFeedbackStore, content_id
from utils.image_io import ImageIO

_analyzer = None


def initialize_worker():
    global _analyzer
    import cv2
    cv2.setNumThreads(1)
    _analyzer = FaceAnalyzer()


def analyse_one(item):
    before = dict(_analyzer.quality_engine.stats)
    item.exif = ExifParser.parse(item.jpg_path)
    _analyzer.analyze_image(item)
    ImageIO.clear_cache()
    delta = {k: v-before[k] for k, v in _analyzer.quality_engine.stats.items()}
    return item, delta


def evaluate(folder, output, names=None, profile=None, workers=1):
    items, seen = [], set()
    for path in sorted(Path(folder).rglob('*')):
        if path.suffix.lower() not in ('.jpg', '.jpeg') or (names and path.name not in names):
            continue
        item = ImageItem(path.stem, path)
        digest = content_id(item)
        if digest not in seen:
            seen.add(digest)
            items.append(item)
    feedback = PhotoFeedbackStore(profile)
    started = time.perf_counter()
    stats = Counter()
    if workers > 1:
        with ProcessPoolExecutor(max_workers=workers, initializer=initialize_worker) as pool:
            results = []
            for i, (item, delta) in enumerate(pool.map(analyse_one, items), 1):
                feedback.apply(item)
                results.append(item)
                stats.update(delta)
                if i % 25 == 0:
                    print(f'{i}/{len(items)} {item.stem}: {item.quality_state}', flush=True)
            items = results
    else:
        initialize_worker()
        try:
            for i, item in enumerate(items, 1):
                item, delta = analyse_one(item)
                feedback.apply(item)
                stats.update(delta)
                if names or len(items) < 40 or i % 25 == 0:
                    print(f'{i}/{len(items)} {item.stem}: {item.quality_state}', flush=True)
        finally:
            _analyzer.close()
    analysed = time.perf_counter()-started
    report = {'album': str(Path(folder).resolve()), 'unique_photos': len(items), 'analysis_seconds': round(analysed, 3),
              'workers': workers, 'engine': dict(stats), 'states': dict(Counter(it.quality_state for it in items)),
              'photos': {it.content_id: asdict(it) for it in items}, 'modes': {}}
    for mode in ('conservative', 'standard', 'aggressive'):
        groups = BurstCluster(mode=mode).cluster(items)
        for group in groups:
            PhotoRanker().rank_group(group)
            assert len(group.selected_items) <= 1
            assert not any(it.user_rejected or it.user_review_required or it.quality_state != 'pass' for it in group.selected_items if it.manual_choice is not True)
        report['modes'][mode] = [{'id': g.group_id, 'items': [it.content_id for it in g.items],
                                  'selected': [it.stem for it in g.selected_items]} for g in groups]
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, default=str, indent=2), encoding='utf-8')
    print(json.dumps({k: report[k] for k in ('unique_photos', 'analysis_seconds', 'engine', 'states')}, ensure_ascii=True), flush=True)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--names', nargs='*')
    parser.add_argument('--profile', type=Path)
    parser.add_argument('--workers', type=int, default=1, choices=range(1, 5))
    args = parser.parse_args()
    evaluate(args.folder, args.output, args.names, args.profile, args.workers)
