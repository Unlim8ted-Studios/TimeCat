# Force effectors and particle emitters

Add **Effector** from the object list to place an invisible rectangular force region. Resize it with the viewport handles or edit its width and height. Force X and Force Y specify acceleration in world units per second squared; positive Y points upward. Choose whether it affects the player, boxes, and particles. It obeys its timeline visibility. Its signal input reverses Initially on while held. Effectors do not collide with characters.

Add **Particle system** to create an emitter. Resize its rectangle to control the spawn area. Rotation rotates that spawn area; particle velocity remains in world axes. Existing point emitters keep their original spawn position until resized. Velocity and lifetime ranges support JSON arrays of two numbers.

Click **Choose color** in Particle settings to use the color picker. Opacity remains a separate field. Particles preview automatically in both the world schematic and Game view; selecting an emitter keeps its preview animated. Previewing does not apply force to level objects. Saving retains the emitter region, color, settings, and timelines.
