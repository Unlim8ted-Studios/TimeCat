"""Compatibility entry point for the full-resolution procedural forest preview.

python -m tools.artwork.art_studies.forest_preview --view
python -m tools.artwork.art_studies.forest_preview --width 1920 --height 1080 --benchmark 60
Use --cpu to compare with the original renderer.
"""
if __package__ in (None, ''):
    import sys
    from pathlib import Path
    sys.path.insert(0,str(Path(__file__).resolve().parents[3]))

from tools.artwork.art_studies.forest.reference import Camera, Forest as ReferenceForest, Noise, Hill, save_image
from tools.artwork.art_studies.forest.renderer import create_renderer
from tools.artwork.art_studies.forest.demo import main, viewer


def Forest(w=960,h=540,seed=612,**options):
    return create_renderer(w,h,seed,**options)


if __name__=='__main__':main()
