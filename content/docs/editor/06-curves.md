# Interpolation and curve editing
[Next: Playtesting](07-playtesting.md)

Interpolation tracks turn timeline time into typed values. They can animate camera motion, rotation, colors, character poses and any compatible graph input.

<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 495" role="img" aria-label="Curve editing directly on the timeline"><title>Curve editing directly on the timeline</title><defs><pattern id="dots" width="18" height="18" patternUnits="userSpaceOnUse"><circle cx="2" cy="2" r="1" fill="#91a5b6" opacity=".13"/></pattern></defs><rect width="900" height="495" rx="14" fill="#151d25"/><text x="24" y="33" font-family="DejaVu Sans, sans-serif" font-size="21" fill="#e4edf0" font-weight="600" text-anchor="start">Curve editing directly on the timeline</text><text x="24" y="55" font-family="DejaVu Sans, sans-serif" font-size="13" fill="#9db0bb" font-weight="400" text-anchor="start">Horizontal position is time; vertical position is the value.</text><rect x="24" y="78" width="852" height="391" rx="6" fill="#202b36" stroke="#3c505e"/><text x="43" y="103" font-family="DejaVu Sans, sans-serif" font-size="15" fill="#e4edf0" font-weight="600" text-anchor="start">Camera X  /  float</text><path d="M91 132 L91 413" stroke="#3c505e" stroke-width="1" fill="none" /><text x="91" y="436" font-family="DejaVu Sans, sans-serif" font-size="12" fill="#9db0bb" font-weight="400" text-anchor="middle">0s</text><path d="M183 132 L183 413" stroke="#3c505e" stroke-width="1" fill="none" /><text x="183" y="436" font-family="DejaVu Sans, sans-serif" font-size="12" fill="#9db0bb" font-weight="400" text-anchor="middle">1s</text><path d="M275 132 L275 413" stroke="#3c505e" stroke-width="1" fill="none" /><text x="275" y="436" font-family="DejaVu Sans, sans-serif" font-size="12" fill="#9db0bb" font-weight="400" text-anchor="middle">2s</text><path d="M367 132 L367 413" stroke="#3c505e" stroke-width="1" fill="none" /><text x="367" y="436" font-family="DejaVu Sans, sans-serif" font-size="12" fill="#9db0bb" font-weight="400" text-anchor="middle">3s</text><path d="M459 132 L459 413" stroke="#3c505e" stroke-width="1" fill="none" /><text x="459" y="436" font-family="DejaVu Sans, sans-serif" font-size="12" fill="#9db0bb" font-weight="400" text-anchor="middle">4s</text><path d="M551 132 L551 413" stroke="#3c505e" stroke-width="1" fill="none" /><text x="551" y="436" font-family="DejaVu Sans, sans-serif" font-size="12" fill="#9db0bb" font-weight="400" text-anchor="middle">5s</text><path d="M643 132 L643 413" stroke="#3c505e" stroke-width="1" fill="none" /><text x="643" y="436" font-family="DejaVu Sans, sans-serif" font-size="12" fill="#9db0bb" font-weight="400" text-anchor="middle">6s</text><path d="M735 132 L735 413" stroke="#3c505e" stroke-width="1" fill="none" /><text x="735" y="436" font-family="DejaVu Sans, sans-serif" font-size="12" fill="#9db0bb" font-weight="400" text-anchor="middle">7s</text><path d="M827 132 L827 413" stroke="#3c505e" stroke-width="1" fill="none" /><text x="827" y="436" font-family="DejaVu Sans, sans-serif" font-size="12" fill="#9db0bb" font-weight="400" text-anchor="middle">8s</text><path d="M91 413 L827 413" stroke="#3c505e" stroke-width="1" fill="none" /><text x="76" y="417" font-family="DejaVu Sans, sans-serif" font-size="12" fill="#9db0bb" font-weight="400" text-anchor="end">0</text><path d="M91 347 L827 347" stroke="#3c505e" stroke-width="1" fill="none" /><text x="76" y="351" font-family="DejaVu Sans, sans-serif" font-size="12" fill="#9db0bb" font-weight="400" text-anchor="end">25</text><path d="M91 281 L827 281" stroke="#3c505e" stroke-width="1" fill="none" /><text x="76" y="285" font-family="DejaVu Sans, sans-serif" font-size="12" fill="#9db0bb" font-weight="400" text-anchor="end">50</text><path d="M91 215 L827 215" stroke="#3c505e" stroke-width="1" fill="none" /><text x="76" y="219" font-family="DejaVu Sans, sans-serif" font-size="12" fill="#9db0bb" font-weight="400" text-anchor="end">75</text><path d="M91 149 L827 149" stroke="#3c505e" stroke-width="1" fill="none" /><text x="76" y="153" font-family="DejaVu Sans, sans-serif" font-size="12" fill="#9db0bb" font-weight="400" text-anchor="end">100</text><path d="M91 387 C168 387 236 180 367 180 C485 180 580 288 643 288 L827 156" stroke="#bb99e0" stroke-width="3" fill="none" stroke-linecap="round"/><path d="M236 180 L485 180" stroke="#efbf79" stroke-width="1.5" fill="none" /><circle cx="236" cy="180" r="6" fill="#efbf79" stroke="#151d25"/><circle cx="485" cy="180" r="6" fill="#efbf79" stroke="#151d25"/><path d="M91 381 l6 6 -6 6 -6 -6Z" stroke="#bb99e0" stroke-width="1" fill="#bb99e0" stroke-linecap="round"/><path d="M367 174 l6 6 -6 6 -6 -6Z" stroke="#efbf79" stroke-width="1" fill="#efbf79" stroke-linecap="round"/><path d="M643 282 l6 6 -6 6 -6 -6Z" stroke="#bb99e0" stroke-width="1" fill="#bb99e0" stroke-linecap="round"/><path d="M827 150 l6 6 -6 6 -6 -6Z" stroke="#bb99e0" stroke-width="1" fill="#bb99e0" stroke-linecap="round"/><path d="M459 127 L459 413" stroke="#80c9a6" stroke-width="2" fill="none" stroke-dasharray="5 4"/><text x="466" y="145" font-family="DejaVu Sans, sans-serif" font-size="12" fill="#80c9a6" font-weight="400" text-anchor="start">Playhead</text><text x="384" y="162" font-family="DejaVu Sans, sans-serif" font-size="13" fill="#efbf79" font-weight="400" text-anchor="start">Selected keyframe</text><text x="43" y="458" font-family="DejaVu Sans, sans-serif" font-size="13" fill="#9db0bb" font-weight="400" text-anchor="start">Drag keys to change time/value. Drag handles to shape Bézier segments.</text></svg>
Curve editing with a selected keyframe and handles

## Create and edit a track

Inside a Timeline group, add an interpolation track, select its value type and name it. Its interpolation node appears in the graph automatically. Switch to the curve view to edit the track.

| Operation | Effect |
| --- | --- |
| Double-click empty curve space | Insert a keyframe. |
| Drag a keyframe horizontally | Change its time. |
| Drag a keyframe vertically | Change its value. |
| Drag a Bézier handle | Change the shape of the adjacent curve. |
| Edit numeric fields | Set exact time, value or handle coordinates. |
| Context menu | Choose interpolation mode or handle type. |
| Box select / multi-select | Edit several keyframes together. |
| Copy, paste, duplicate | Reuse keyframes and tracks. |
| Delete | Remove selected keyframes. |
| Snap | Align keys to time increments, events or other keys. |
| Zoom, pan, frame selection | Navigate the time and value axes. |

Undo and redo apply to curve changes. Traditional timeline and curve views share the same keyframes, so edits in either view appear in both.

## Choose an interpolation mode

The outgoing interpolation mode of a keyframe controls the segment to the next keyframe. Mix modes within the same track.

<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 330" role="img" aria-label="Interpolation modes"><title>Interpolation modes</title><defs><pattern id="dots" width="18" height="18" patternUnits="userSpaceOnUse"><circle cx="2" cy="2" r="1" fill="#91a5b6" opacity=".13"/></pattern></defs><rect width="900" height="330" rx="14" fill="#151d25"/><text x="24" y="33" font-family="DejaVu Sans, sans-serif" font-size="21" fill="#e4edf0" font-weight="600" text-anchor="start">Interpolation modes</text><text x="24" y="55" font-family="DejaVu Sans, sans-serif" font-size="13" fill="#9db0bb" font-weight="400" text-anchor="start">Each segment can use a different mode.</text><rect x="35" y="88" width="254" height="204" rx="6" fill="#222e38" stroke="#3c505e"/><text x="52" y="115" font-family="DejaVu Sans, sans-serif" font-size="16" fill="#e4edf0" font-weight="600" text-anchor="start">Constant</text><path d="M53 137 V257 H271" stroke="#9db0bb" stroke-width="1" fill="none" stroke-linecap="round"/><g transform="translate(53 153)"><path d="M0 80 H218 V0" stroke="#bb99e0" stroke-width="3" fill="none" stroke-linecap="round"/><circle cx="0" cy="80" r="5" fill="#efbf79" stroke="#151d25"/><circle cx="218" cy="0" r="5" fill="#efbf79" stroke="#151d25"/></g><text x="52" y="279" font-family="DejaVu Sans, sans-serif" font-size="12" fill="#9db0bb" font-weight="400" text-anchor="start">Hold, then jump</text><rect x="323" y="88" width="254" height="204" rx="6" fill="#222e38" stroke="#3c505e"/><text x="340" y="115" font-family="DejaVu Sans, sans-serif" font-size="16" fill="#e4edf0" font-weight="600" text-anchor="start">Linear</text><path d="M341 137 V257 H559" stroke="#9db0bb" stroke-width="1" fill="none" stroke-linecap="round"/><g transform="translate(341 153)"><path d="M0 80 L218 0" stroke="#bb99e0" stroke-width="3" fill="none" stroke-linecap="round"/><circle cx="0" cy="80" r="5" fill="#efbf79" stroke="#151d25"/><circle cx="218" cy="0" r="5" fill="#efbf79" stroke="#151d25"/></g><text x="340" y="279" font-family="DejaVu Sans, sans-serif" font-size="12" fill="#9db0bb" font-weight="400" text-anchor="start">Uniform rate</text><rect x="611" y="88" width="254" height="204" rx="6" fill="#222e38" stroke="#3c505e"/><text x="628" y="115" font-family="DejaVu Sans, sans-serif" font-size="16" fill="#e4edf0" font-weight="600" text-anchor="start">Bézier</text><path d="M629 137 V257 H847" stroke="#9db0bb" stroke-width="1" fill="none" stroke-linecap="round"/><g transform="translate(629 153)"><path d="M0 80 C100 80 118 0 218 0" stroke="#bb99e0" stroke-width="3" fill="none" stroke-linecap="round"/><circle cx="0" cy="80" r="5" fill="#efbf79" stroke="#151d25"/><circle cx="218" cy="0" r="5" fill="#efbf79" stroke="#151d25"/></g><text x="628" y="279" font-family="DejaVu Sans, sans-serif" font-size="12" fill="#9db0bb" font-weight="400" text-anchor="start">Editable time/value handles</text></svg>
Constant, linear and Bézier interpolation

| Mode | Typical use |
| --- | --- |
| Constant | Hold a value until the next keyframe; switches and discrete values. |
| Linear | Move at a constant rate between two values. |
| Bézier | Precisely shape acceleration and deceleration using handles. |
| Quadratic / Cubic / Quartic / Quintic | Polynomial easing. |
| Sine / Exponential / Circular | Smooth or sharply accelerating transitions. |
| Back / Elastic / Bounce | Overshoot, oscillation or bouncing effects. |

Easing modes support Ease In, Ease Out and Ease In/Out where applicable. For example, Ease In slows the beginning of a movement and accelerates toward the next keyframe.

## Manual Bézier handles

A Bézier segment is shaped by the outgoing handle of its first keyframe and the incoming handle of its second keyframe. Horizontal handle coordinates affect timing; vertical coordinates affect the value and slope. The editor evaluates the curve as a function of time and prevents invalid time curves.

| Handle type | Behavior |
| --- | --- |
| Automatic | Smooth handles calculated from neighboring keys. |
| Automatic clamped | Automatic smoothing with reduced unwanted overshoot. |
| Aligned | Opposite handles remain collinear. |
| Free | Each handle can be positioned independently. |
| Vector | Straight handles toward neighboring keyframes. |

Overshoot can be useful for motion and impact effects. Enable value clamping when the destination has a valid range, such as opacity or volume.

## Types and channels

Floats interpolate directly; integers use the runtime's consistent rounding rule. Vectors and colors can be expanded into individually editable component channels. Angles can use shortest-path interpolation to avoid unnecessary rotations. Boolean, string and entity reference tracks use constant interpolation.

## Worked example: camera pan

Create a Float track named Camera X. Add keys at 0 s = 20, 2 s = 20, 5 s = 80 and 8 s = 20. Set the first segment to Constant, the second to Bézier, and the third to Linear. Select the key at 5 s and drag it vertically to increase the target position; adjust its handles to soften the arrival. Connect the track's value and playback-update event to the camera setter, then scrub the preview to check the result.

A track returns its keyed value at the playhead, independently of render FPS. A setter applies that value when its execution input is triggered.
