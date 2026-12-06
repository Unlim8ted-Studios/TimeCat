# Finding and editing game content

Start in the world map and double-click a room. Its **Nodes** view contains
level wiring and that room's story entry points. Objects appear here when wired
or deliberately dragged in from the object list; decorative objects do not fill
the canvas.

## Story and cutscenes

Converted cutscene cards open their timeline directly. Select a phase marker or
animation track to edit its timing, then follow its connected nodes for camera,
dialogue, movement and transitions. Graph groups contain supporting setup and drawing.
The implementation is authoritative: edits are compiled into the game's existing
classes, rather than stored as a disconnected diagram.

The opening fall is **The fall into the laboratory**, on level 1 (`origin`).
The fatal chase fall and reset are entry points on `rat_chase_6`. Shared scenes
open their shared definition, so editing one does not create divergent copies.
The Libraries list provides the same entry points for quick navigation.

## Level layout and puzzle wiring

Geometry, objects, checkpoints and date-specific properties belong to each
`content/levels/levelN.timecat` file. Use the world inspector for placement and exposed
properties. Use the level graph for connections between objects. Arrange lays
out connected nodes without changing their wiring.

## Entity behavior and appearance

Reusable definitions live in `content/entities/**/*.timecat`. Open an instance's definition
to edit its named methods and their graphs. Instance properties remain independent.
Drawing calls, values, assignments and state phases have descriptive node labels.
Artwork and entity-specific helper graphs are embedded in the owning entity file. Use **More tools > Helper graphs** to open an embedded helper, then **Graph groups** to select its function. The cat owns its tail and timelapse behavior; the rat owns its pose helpers; the vent owns its cover drawings and climbing helpers.

## Engine and tooling

`content/` loads and runs node content; `compiler/` generates release code;
`editor/` contains the native workspace and these guides; `engine/render/` contains
renderers and vector drawing; `engine/ui/` contains input and game interface modules.
`engine/softlock.py` handles conservative trap detection, while `engine/mechanics.py` owns the
recovery sequence. `tools/tests/` contains verification only.
`engine/entities.py` loads entity definitions from assets, and `engine/scenes.py`
coordinates campaign scenes. The old root entity shim and empty level package
are no longer needed; editable levels live in `content/levels/`.

Saves format JSON automatically. The softlock detector waits for repeated proof
of a physical trap, considers both dates and reachable pressure plates, and
suspends during cinematic control locks. An uncertain or over-budget search
never triggers death. Confirmed traps enter the timelapse/death recovery.
