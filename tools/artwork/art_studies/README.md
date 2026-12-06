# Future artwork workbench

The game and editor use the normal pixel-grid artwork. Experimental full-resolution art lives here so it can develop independently.

```text
python -m pip install -r art_studies/requirements.txt
python -m tools.artwork.art_studies.forest --view
```

To export and benchmark:

```text
python -m tools.artwork.art_studies.forest --width 1920 --height 1080 --benchmark 30 --output .cache/forest-study.png
```

Use `--cpu` to compare the original procedural reference. The GPU preview keeps geometry, noise and shading on the graphics card. No terrain from this study becomes a game collider.

| Location | Contents |
| --- | --- |
| `forest/reference.py` | Original procedural forest implementation |
| `forest/gpu.py` | GPU rendering and persistent scene buffers |
| `forest/shaders/` | Terrain, vegetation, clouds and material shaders |
| `forest/demo.py` | Standalone preview, image export and benchmark |
| `assets/` | Experimental authored style/entity recipes, outside the game registry |
| `forest/adapter.py` | Optional future integration bridge; inactive in the campaign |

The house study is unfinished and is not a replacement for the playable house. No generated bitmap artwork is included.
