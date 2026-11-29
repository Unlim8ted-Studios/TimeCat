# Node reference
[Next: Projects and publishing](09-projects.md)

Use the searchable node palette to find operations by name or category. The following reference describes operation families and their purpose. Exact sockets depend on the operation and selected value type.

## Control flow and logic

| Operations | Purpose |
| --- | --- |
| If / Else, Switch / Match | Choose execution paths. |
| Sequence | Run actions in a defined order. |
| For, For Each, While | Repeat operations over ranges, collections or conditions. |
| Break, Continue, Return | Control loop and function execution. |
| Do Once, Reset Do Once, Gate, Toggle | Control whether execution passes. |
| Condition Event | React to current values and Boolean transitions. |
| AND, OR, NOT, equality, comparisons | Combine or test values. |
| Select, null / validity checks, Changed | Choose values and detect changes. |

## Math and collections

| Operations | Purpose |
| --- | --- |
| Add, Subtract, Multiply, Divide, Modulo, Power, Root | Numeric computation. |
| Abs, Min, Max, Clamp, Round, Floor, Ceiling | Numeric limits and conversion. |
| Sin, Cos, Tan, angle normalization | Periodic motion and rotation. |
| Random, seeded Random, Noise | Variation and reproducible randomness. |
| Interpolate, Map Range | Convert values between ranges. |
| Vector construction, decomposition, arithmetic, dot, normalize | Spatial calculations. |
| Distance, Angle | Relations between positions and directions. |
| Get / Set Variable | Read or update typed state. |
| Array / Dictionary, index, assignment | Build and access collections. |
| Append, Insert, Remove, Clear, Length, Contains, Find, Sort, Copy, Compare | Manage collections. |

## Entities, physics and camera

| Operations | Purpose |
| --- | --- |
| Self, Player, Reference by ID | Obtain entity handles. |
| Find by Definition / Tag, Nearest, Within Region / Radius | Query entities. |
| Get / Set Property | Read or change exposed entity values. |
| Spawn, Destroy, Enable, Disable | Manage entity lifecycle. |
| Parent, Children, Validity | Inspect relationships and references. |
| Send Event, Damage, Heal, Inspect State | Interact with entities. |
| Position, Velocity, Force, Impulse, Gravity, Move | Control movement. |
| Collision, Overlap, Raycast, Grounded, Bounds | Query physical state. |
| Physics Enable, Collision Layer / Mask | Configure physical interactions. |
| Camera Position, Target, Follow, Move, Zoom, Shake, Bounds | Direct the camera. |
| Lock / Unlock, Auto Follow, Restore Camera | Control normal camera behavior. |
| Key / Action Pressed, Held, Released, Mouse Position / Buttons | Read input. |
| Enable / Disable Input or Action | Restrict controls, such as during a cutscene. |

## Drawing and animation

| Operations | Purpose |
| --- | --- |
| Rectangle, Line, Polygon, Circle, Ellipse | Draw geometry. |
| Vector Path, Bézier Path, Sprite, Text, Artwork Reference | Draw reusable artwork or text. |
| Gradient, Color, Opacity | Control appearance. |
| Transform, Translate, Rotate, Scale, Clip | Position and manipulate drawings. |
| Drawing Layer, Drawing Group | Organize rendering. |
| Timeline, Timeline Event, Timeline Interpolation | Schedule actions and animate values. |
| Play / Pause / Stop Animation, State, Frame, Finished, Speed | Control animation playback. |
| Blend, Rig, Pose, Transform Animation | Animate artwork and character parts. |
| Create / Configure Emitter, Emit, Start / Stop Emission | Control particles. |
| Lifetime, Particle Velocity / Color / Size | Configure particle properties. |
| Lighting, Screen Effects, Environment Effects | Control visual effects. |

## Audio, dialogue and interface

| Operations | Purpose |
| --- | --- |
| Play Sound / Music, Stop, Pause, Resume | Audio playback. |
| Volume, Pitch, Loop, Fade, Music Transition | Shape audio behavior. |
| Playback Position, Finished, Positional Audio | Synchronize audio with game events. |
| Show / Hide Dialogue, Speaker, Text, Choices | Display conversations. |
| Wait for Confirmation, Dialogue Completed | Coordinate interactive dialogue. |
| Notification, Show / Hide UI, Health Bar, Overlay | Control interface elements. |

## Time, events and progression

| Operations | Purpose |
| --- | --- |
| Initialize, Update, Draw | Entity and graph lifecycle. |
| Spawn / Destroy, Collision Enter / Stay / Exit, Death, Damage | Gameplay events. |
| Custom Event, Event Parameters | Communicate between graphs. |
| Delay, Timer, Cooldown, Previous Value | Stateful timing operations. |
| Elapsed Time, Delta Time | Simulation time data. |
| Timeline Started / Finished / Looped | Sequence lifecycle events. |
| Current Era, Change Era, Time Travel Event | Era interactions subject to causality. |
| Enable / Disable Time Travel, Query Other Era, Persistent State | Control and inspect temporal behavior. |
| Checkpoint, Respawn, Save / Retrieve Progress | Game progression. |
| Transition / Restart / Complete Level, End Game | Flow between levels and ending sequences. |

## Rules for using nodes

Data outputs describe values; execution outputs initiate actions. Keep Draw graphs free of gameplay state changes. Use explicit state and feedback nodes instead of circular data connections. Use named actions rather than hardcoded input keys when possible, and ensure time-travel and checkpoint behavior matches the intended persistence settings.
