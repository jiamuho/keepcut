"""Public beta storage is isolated from development photos and preferences."""
import os
import sys
from pathlib import Path

APP_VERSION = "0.1.0-beta.2"
SETTINGS_ORGANIZATION = "KeepCut"
SETTINGS_APPLICATION = "KeepCutBeta"


def data_dir() -> Path:
    # Explicit override is useful for tests and diagnostics, never bundled data.
    override = os.environ.get("KEEPCUT_DATA_DIR")
    if override:
        return Path(override).expanduser().resolve()
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local"))
    elif sys.platform == "darwin":
        base = Path.home() / "Library/Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share"))
    return base / "KeepCut Beta"


def resource_path(*parts: str) -> Path:
    return Path(__file__).resolve().parents[1].joinpath(*parts)
