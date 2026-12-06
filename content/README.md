# Authored content

- `project.timecat`: official campaign metadata.
- `levels/`: individual levels and their embedded story and cutscene graphs.
- `entities/`: reusable entity definitions and their embedded artwork and animation.
- `story/`: narrative source material and outlines; runtime story graphs stay with their owning levels.
- `audio/music/`: music recordings and editable composition sources.
- `audio/sfx/`: sound effects.
- `branding/`: application icon sources, exports and presentation images.
- `docs/`: the authoritative editor, scripting, modding and example documentation.

Runtime loaders and graph execution live in `engine/content/`. Editable custom projects use the same `content/` layout. Release builds encode and package audio separately.
