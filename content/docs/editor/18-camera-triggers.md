# Camera trigger boxes

Add **CameraTrigger** and select it in the world view. Two rectangles appear:

- **Yellow: Trigger area.** Resize its handles to choose where the player activates the camera change.
- **Blue: Camera view.** Drag the blue box outside the activation area to reposition it. Resize its eight blue handles to choose the destination view size. Editing the target box leaves the activation area unchanged. Moving the whole entity moves both boxes together.

Choose **Affect size**, **Affect position**, or both in Settings. Size-only keeps ordinary player-following behavior and applies the blue box's size. Position-only centers the current-sized view on the blue box. With both enabled, the camera moves to and fits the blue rectangle; extra space may appear to match the window's aspect ratio.

**Transition seconds** smooths changes; `0` applies them immediately. **Restore on exit** returns to ordinary framing after leaving the trigger. Disable it to keep the change. **Priority** chooses between overlapping boxes, and **Timelines** controls where the trigger exists.

Target X/Y are the blue rectangle's bottom-left coordinates. Target Width/Height control its dimensions. Older triggers with zero target dimensions keep using the original Zoom value. Offsets adjust the final framing. The trigger uses the player's center, has no collision, and stays invisible in game. Cutscenes and locked cameras take precedence.

## Shake controls

Enable **Affect shake** to add camera shake while inside the region. **Shake strength** is the maximum displacement in world units, and **Shake speed** controls how quickly it moves. **Shake horizontal** and **Shake vertical** enable each axis independently. The normal Transition seconds setting smooths shake in and out; Restore on exit also applies to shake. You can disable Affect size and Affect position to create a shake-only region. Cutscene and locked cameras suppress trigger shake.
