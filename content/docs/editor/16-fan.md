# Fan

Search **Fan** in Add Objects. Place it in either timeline, then edit its properties in the inspector.

| Property | Meaning |
| --- | --- |
| Initially on | Default state with no input |
| Wind power | Acceleration applied to movable objects |
| Wind distance | Reach in world units |
| Wind width | Width of the air stream |
| Direction | Degrees: 0 right, 90 up, 180 left, 270 down |
| Signal | Held Boolean input that reverses the default state |
| Active | Current running state |

Connect a pressure plate's **pressed** output to the fan's **signal** input. An initially-on fan stops while the plate is held and resumes when released. An initially-off fan does the opposite. Logic nodes can drive the same input.

The rotor animates while running, and short-lived airflow particles show the wind direction and range. Wind affects the cat, boxes, loose props and particles inside its directional reach, with a gradual falloff. Static laboratory geometry stays in place.

The fan is a reusable human-authored entity graph in `content/entities/puzzles/fan.timecat`. Its Update graph combines the default state with the held input and runs the general **Physics / Wind** node. Its Draw graph builds the housing and rotor.
