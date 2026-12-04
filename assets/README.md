# Assets

- `music/`: music and its editable composition sources.
- `SFX/`: sound effects.
- `audio/`: optional audio location for custom projects. Playback resolves filenames across these folders.
- `icons/`: application icon source (`timecat.svg`), Pygame PNG and multi-size
  Windows ICO. Rebuild exports with `python -m tools.build_icon`.

`content/assets.py` resolves development paths. Custom projects can override
audio in their own `assets/audio/` directory. Official releases encode and pack
source audio into `audio.tcat`; application icons are staged separately.

Level geometry, entity artwork, animation and story graphs remain editable
`.timecat` content in `levels/` and `entities/`. They belong with their definitions.
