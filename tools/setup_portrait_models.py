"""Install exact local portrait models. Never downloads while analysing photos."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
import urllib.request

DESTINATION = Path(__file__).resolve().parents[1] / 'assets/models/portrait'


def install(source=None, destination=DESTINATION):
    manifest = json.loads((DESTINATION / 'manifest.json').read_text(encoding='utf-8'))
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    for name, spec in manifest.items():
        target = destination / name
        if target.exists() and hashlib.sha256(target.read_bytes()).hexdigest() == spec['sha256']:
            print(f'{name}: verified', flush=True)
            continue
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(dir=destination, delete=False) as stream:
                temporary = Path(stream.name)
                if source:
                    with (Path(source) / name).open('rb') as original:
                        shutil.copyfileobj(original, stream)
                else:
                    with urllib.request.urlopen(spec['url'], timeout=60) as response:
                        shutil.copyfileobj(response, stream)
            if temporary.stat().st_size != spec['size'] or hashlib.sha256(temporary.read_bytes()).hexdigest() != spec['sha256']:
                raise ValueError(f'{name}: checksum mismatch; existing model preserved')
            os.replace(temporary, target)
            print(f'{name}: installed and verified', flush=True)
        finally:
            if temporary and temporary.exists():
                temporary.unlink()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, help='Use already downloaded models instead of network')
    install(parser.parse_args().source)
