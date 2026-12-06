# Camera trigger boxes

Add **CameraTrigger** from Add objects. Place it over the part of the level that should change the camera, then resize it using the same handles as other regions.

- **Zoom** controls visible world size. `1` is the normal view; `1.5` shows 50% more world, and `0.75` moves closer.
- **Transition seconds** controls smoothing. `0` switches immediately.
- **Restore on exit** returns to the previous camera size when the player leaves. Disable it to keep the new view after leaving.
- **Offset X / Y** shifts the framing in world units while active.
- **Priority** chooses the region when several overlap; higher numbers win.
- **Timelines** controls where the trigger exists.

The region activates when the center of the player enters. It is invisible in game and has no collision. Scripted cutscenes and locked cameras take precedence.
