# Entities and artwork
[Next: Timelines](05-timelines.md)

An entity definition is a reusable package of behavior, appearance and properties. Instances of a definition can have different positions, values and runtime states.

<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 355" role="img" aria-label="Entity definition vs. instance"><title>Entity definition vs. instance</title><defs><pattern id="dots" width="18" height="18" patternUnits="userSpaceOnUse"><circle cx="2" cy="2" r="1" fill="#91a5b6" opacity=".13"/></pattern></defs><rect width="900" height="355" rx="14" fill="#151d25"/><text x="24" y="33" font-family="DejaVu Sans, sans-serif" font-size="21" fill="#e4edf0" font-weight="600" text-anchor="start">Entity definition vs. instance</text><text x="24" y="55" font-family="DejaVu Sans, sans-serif" font-size="13" fill="#9db0bb" font-weight="400" text-anchor="start">Shared behavior and appearance; independent runtime state.</text><rect x="335" y="82" width="230" height="103" rx="6" fill="#324658" stroke="#3c505e"/><text x="450" y="109" font-family="DejaVu Sans, sans-serif" font-size="17" fill="#e4edf0" font-weight="600" text-anchor="middle">Door definition</text><text x="450" y="134" font-family="DejaVu Sans, sans-serif" font-size="13" fill="#9db0bb" font-weight="400" text-anchor="middle">Initialize · Update · Draw</text><text x="450" y="155" font-family="DejaVu Sans, sans-serif" font-size="12" fill="#9db0bb" font-weight="400" text-anchor="middle">Properties · Events · Functions</text><path d="M450 185 V208 H225 V230 M450 208 H675 V230" stroke="#79b8e5" stroke-width="2" fill="none" stroke-linecap="round"/><rect x="80" y="230" width="290" height="94" rx="6" fill="#222e38" stroke="#3c505e"/><text x="98" y="257" font-family="DejaVu Sans, sans-serif" font-size="17" fill="#e4edf0" font-weight="600" text-anchor="start">Door A</text><text x="98" y="282" font-family="DejaVu Sans, sans-serif" font-size="14" fill="#e4edf0" font-weight="400" text-anchor="start">Open amount: 0.2</text><text x="98" y="306" font-family="DejaVu Sans, sans-serif" font-size="12" fill="#9db0bb" font-weight="400" text-anchor="start">Unique ID · own state</text><rect x="530" y="230" width="290" height="94" rx="6" fill="#222e38" stroke="#3c505e"/><text x="548" y="257" font-family="DejaVu Sans, sans-serif" font-size="17" fill="#e4edf0" font-weight="600" text-anchor="start">Door B</text><text x="548" y="282" font-family="DejaVu Sans, sans-serif" font-size="14" fill="#e4edf0" font-weight="400" text-anchor="start">Open amount: 0.9</text><text x="548" y="306" font-family="DejaVu Sans, sans-serif" font-size="12" fill="#9db0bb" font-weight="400" text-anchor="start">Unique ID · own state</text></svg>
Shared definitions and independent instances

## Create a reusable entity

1. Create a custom entity definition and name it.
2. Define typed properties with default values, such as Health, Speed and Color.
3. Open Initialize to establish initial state and create required children.
4. Open Update to connect movement, physics and gameplay decisions.
5. Open Draw to define artwork and appearance using drawing nodes or imported artwork.
6. Define custom events and public sockets for interaction with level graphs.
7. Save the definition and place instances in a level. Override instance properties through the inspector.

| Graph or section | Purpose |
| --- | --- |
| Initialize | Set initial values and spawn initial children. |
| Update | Behavior, physics, timers and gameplay state. |
| Draw | Shapes, sprites, text, transforms and visual effects. |
| Events | Collision, damage, death, time travel and custom signals. |
| Properties | Typed defaults and instance overrides. |
| Children | Multipart entities and nested definitions. |
| Functions | Reusable internal logic. |

Double-click a custom entity to open its definition. Editing a shared definition affects all instances. Make an instance unique if it needs its own independent definition.

## Dynamic artwork

Combine existing vector drawing primitives, imported SVG artwork, sprites, transforms, colors and reusable drawing groups. Store static geometry as artwork data rather than creating a programming node for every coordinate.

For health-dependent color, read Health, normalize it to 0–1, and interpolate between two colors. Feed the result to the Fill input of a drawing node. For movement animation, read velocity or a Timeline Interpolation value and use it to transform a pose.

Draw graphs must not change gameplay state. Animation clocks and gameplay effects should advance in the simulation, not when a frame is rendered.

## Variables and eras

| Persistence | Purpose |
| --- | --- |
| Timeline-local | Separate state for each era. |
| Persistent | Carry state across time travel. |
| Causal | Apply past changes according to the game's causality rules. |
| Temporary | Reset at the configured lifecycle transition. |

Choose persistence deliberately for health, timers, animation progress and one-shot events. These options are subject to the world's causality rules, not a way to bypass them.

## Official entities

Official characters and bosses expose approved properties and sockets. Their private graphs are not editable in the distributed player editor. Editable example entities are useful starting points for custom behavior.
