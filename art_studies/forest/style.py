"""Read the forest's authored settings from its owning entity definition."""
from functools import lru_cache
from pathlib import Path
import json

STYLE_PATH=Path(__file__).resolve().parents[1]/'assets/procedural_forest.timecat'

@lru_cache(maxsize=4)
def _read(path,stamp):
    return json.loads(Path(path).read_text(encoding='utf-8'))['blueprint']['flags']['forest_style']

def load_style(path=STYLE_PATH):
    path=Path(path)
    return _read(str(path),path.stat().st_mtime_ns)
