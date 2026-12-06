# Timelines and cutscenes
[Next: Curves](06-curves.md)

A Timeline is a specialized node group. It can be used in a level, an entity or another compatible group. It is not limited to cutscenes: use it for boss attack patterns, moving platforms, animation, lighting or music transitions.

<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 560" role="img" aria-label="Timeline node: inside and outside"><title>Timeline node: inside and outside</title><defs><pattern id="dots" width="18" height="18" patternUnits="userSpaceOnUse"><circle cx="2" cy="2" r="1" fill="#91a5b6" opacity=".13"/></pattern></defs><rect width="900" height="560" rx="14" fill="#151d25"/><text x="24" y="33" font-family="DejaVu Sans, sans-serif" font-size="21" fill="#e4edf0" font-weight="600" text-anchor="start">Timeline node: inside and outside</text><text x="24" y="55" font-family="DejaVu Sans, sans-serif" font-size="13" fill="#9db0bb" font-weight="400" text-anchor="start">A timeline is a graph group, not a separate scripting system.</text><path d="M220 137 C284.8 137 290.2 137 355 137" stroke="#e4edf0" stroke-width="2.4" fill="none" stroke-linecap="round"/><path d="M535 137 C592.6 137 597.4 137 655 137" stroke="#e4edf0" stroke-width="2.4" fill="none" stroke-linecap="round"/><rect x="40" y="91" width="180" height="64" rx="6" fill="#222e38" stroke="#3c505e"/><rect x="40" y="91" width="180" height="28" rx="5" fill="#85566b" stroke="#85566b"/><text x="50" y="110" font-family="DejaVu Sans, sans-serif" font-size="13" fill="#e4edf0" font-weight="600" text-anchor="start">Condition Event</text><circle cx="220" cy="137" r="4" fill="#e4edf0" stroke="#151d25"/><text x="210" y="141" font-family="DejaVu Sans, sans-serif" font-size="12" fill="#e4edf0" font-weight="400" text-anchor="end">First True</text><rect x="355" y="91" width="180" height="64" rx="6" fill="#222e38" stroke="#3c505e"/><rect x="355" y="91" width="180" height="28" rx="5" fill="#74548f" stroke="#74548f"/><text x="365" y="110" font-family="DejaVu Sans, sans-serif" font-size="13" fill="#e4edf0" font-weight="600" text-anchor="start">Timeline</text><circle cx="355" cy="137" r="4" fill="#e4edf0" stroke="#151d25"/><text x="365" y="141" font-family="DejaVu Sans, sans-serif" font-size="12" fill="#e4edf0" font-weight="400" text-anchor="start">Start</text><circle cx="535" cy="137" r="4" fill="#e4edf0" stroke="#151d25"/><text x="525" y="141" font-family="DejaVu Sans, sans-serif" font-size="12" fill="#e4edf0" font-weight="400" text-anchor="end">Finished</text><rect x="655" y="91" width="200" height="64" rx="6" fill="#222e38" stroke="#3c505e"/><rect x="655" y="91" width="200" height="28" rx="5" fill="#3e735c" stroke="#3e735c"/><text x="665" y="110" font-family="DejaVu Sans, sans-serif" font-size="13" fill="#e4edf0" font-weight="600" text-anchor="start">Activate boss</text><circle cx="655" cy="137" r="4" fill="#e4edf0" stroke="#151d25"/><text x="665" y="141" font-family="DejaVu Sans, sans-serif" font-size="12" fill="#e4edf0" font-weight="400" text-anchor="start">Exec</text><text x="450" y="187" font-family="DejaVu Sans, sans-serif" font-size="15" fill="#bb99e0" font-weight="600" text-anchor="middle">Double-click Timeline ↓</text><rect x="24" y="204" width="852" height="330" rx="6" fill="url(#dots)" stroke="#3c505e"/><text x="38" y="226" font-family="DejaVu Sans, sans-serif" font-size="13" fill="#9db0bb" font-weight="600" text-anchor="start">Timeline / internal graph</text><path d="M231 287 C280.92 287 285.08 287 335 287" stroke="#e4edf0" stroke-width="2.4" fill="none" stroke-linecap="round"/><path d="M231 374 C280.92 374 285.08 374 335 374" stroke="#79b8e5" stroke-width="2.4" fill="none" stroke-linecap="round"/><rect x="45" y="241" width="186" height="64" rx="6" fill="#222e38" stroke="#3c505e"/><rect x="45" y="241" width="186" height="28" rx="5" fill="#85566b" stroke="#85566b"/><text x="55" y="260" font-family="DejaVu Sans, sans-serif" font-size="13" fill="#e4edf0" font-weight="600" text-anchor="start">Event • 0.0 s</text><circle cx="231" cy="287" r="4" fill="#e4edf0" stroke="#151d25"/><text x="221" y="291" font-family="DejaVu Sans, sans-serif" font-size="12" fill="#e4edf0" font-weight="400" text-anchor="end">Exec</text><rect x="335" y="241" width="190" height="64" rx="6" fill="#222e38" stroke="#3c505e"/><rect x="335" y="241" width="190" height="28" rx="5" fill="#3e735c" stroke="#3e735c"/><text x="345" y="260" font-family="DejaVu Sans, sans-serif" font-size="13" fill="#e4edf0" font-weight="600" text-anchor="start">Lock player input</text><circle cx="335" cy="287" r="4" fill="#e4edf0" stroke="#151d25"/><text x="345" y="291" font-family="DejaVu Sans, sans-serif" font-size="12" fill="#e4edf0" font-weight="400" text-anchor="start">Exec</text><rect x="45" y="328" width="186" height="64" rx="6" fill="#222e38" stroke="#3c505e"/><rect x="45" y="328" width="186" height="28" rx="5" fill="#74548f" stroke="#74548f"/><text x="55" y="347" font-family="DejaVu Sans, sans-serif" font-size="13" fill="#e4edf0" font-weight="600" text-anchor="start">Camera X curve</text><circle cx="231" cy="374" r="4" fill="#79b8e5" stroke="#151d25"/><text x="221" y="378" font-family="DejaVu Sans, sans-serif" font-size="12" fill="#e4edf0" font-weight="400" text-anchor="end">Value</text><rect x="335" y="328" width="190" height="64" rx="6" fill="#222e38" stroke="#3c505e"/><rect x="335" y="328" width="190" height="28" rx="5" fill="#3e735c" stroke="#3e735c"/><text x="345" y="347" font-family="DejaVu Sans, sans-serif" font-size="13" fill="#e4edf0" font-weight="600" text-anchor="start">Camera position</text><circle cx="335" cy="374" r="4" fill="#79b8e5" stroke="#151d25"/><text x="345" y="378" font-family="DejaVu Sans, sans-serif" font-size="12" fill="#e4edf0" font-weight="400" text-anchor="start">X</text><text x="557" y="280" font-family="DejaVu Sans, sans-serif" font-size="13" fill="#9db0bb" font-weight="400" text-anchor="start">Add or move markers</text><text x="557" y="300" font-family="DejaVu Sans, sans-serif" font-size="13" fill="#e4edf0" font-weight="400" text-anchor="start">→ corresponding nodes update</text><text x="557" y="365" font-family="DejaVu Sans, sans-serif" font-size="13" fill="#9db0bb" font-weight="400" text-anchor="start">Curve output is sampled</text><text x="557" y="385" font-family="DejaVu Sans, sans-serif" font-size="13" fill="#e4edf0" font-weight="400" text-anchor="start">→ apply on playback update</text><rect x="35" y="422" width="830" height="100" rx="6" fill="#26333d" stroke="#3c505e"/><text x="47" y="440" font-family="DejaVu Sans, sans-serif" font-size="12" fill="#e4edf0" font-weight="400" text-anchor="start">Events</text><text x="47" y="485" font-family="DejaVu Sans, sans-serif" font-size="12" fill="#e4edf0" font-weight="400" text-anchor="start">Camera X</text><path d="M160 448 L160 516" stroke="#3c505e" stroke-width="1" fill="none" /><text x="160" y="443" font-family="DejaVu Sans, sans-serif" font-size="11" fill="#9db0bb" font-weight="400" text-anchor="middle">0s</text><path d="M272 448 L272 516" stroke="#3c505e" stroke-width="1" fill="none" /><text x="272" y="443" font-family="DejaVu Sans, sans-serif" font-size="11" fill="#9db0bb" font-weight="400" text-anchor="middle">1s</text><path d="M384 448 L384 516" stroke="#3c505e" stroke-width="1" fill="none" /><text x="384" y="443" font-family="DejaVu Sans, sans-serif" font-size="11" fill="#9db0bb" font-weight="400" text-anchor="middle">2s</text><path d="M496 448 L496 516" stroke="#3c505e" stroke-width="1" fill="none" /><text x="496" y="443" font-family="DejaVu Sans, sans-serif" font-size="11" fill="#9db0bb" font-weight="400" text-anchor="middle">3s</text><path d="M608 448 L608 516" stroke="#3c505e" stroke-width="1" fill="none" /><text x="608" y="443" font-family="DejaVu Sans, sans-serif" font-size="11" fill="#9db0bb" font-weight="400" text-anchor="middle">4s</text><path d="M720 448 L720 516" stroke="#3c505e" stroke-width="1" fill="none" /><text x="720" y="443" font-family="DejaVu Sans, sans-serif" font-size="11" fill="#9db0bb" font-weight="400" text-anchor="middle">5s</text><path d="M832 448 L832 516" stroke="#3c505e" stroke-width="1" fill="none" /><text x="832" y="443" font-family="DejaVu Sans, sans-serif" font-size="11" fill="#9db0bb" font-weight="400" text-anchor="middle">6s</text><path d="M160 455 l6 6 -6 6 -6 -6Z" stroke="#d98ea4" stroke-width="1" fill="#d98ea4" stroke-linecap="round"/><path d="M384 455 l6 6 -6 6 -6 -6Z" stroke="#d98ea4" stroke-width="1" fill="#d98ea4" stroke-linecap="round"/><path d="M720 455 l6 6 -6 6 -6 -6Z" stroke="#d98ea4" stroke-width="1" fill="#d98ea4" stroke-linecap="round"/><path d="M160 506 C280 506 340 478 496 478 S650 506 832 506" stroke="#bb99e0" stroke-width="2.5" fill="none" stroke-linecap="round"/><path d="M496 448 L496 516" stroke="#efbf79" stroke-width="2" fill="none" /></svg>
A Timeline group and its internal graph

## Create a Timeline

1. Add a Timeline node in the parent graph and give it a descriptive name.
2. Connect an execution event to Start. For a one-shot cutscene, use the First True output of a Condition Event.
3. Double-click the Timeline node. Its internal graph opens and its timeline panel appears automatically.
4. Set a duration and add event markers or interpolation tracks.
5. Connect each generated event or interpolation node to the desired operations.
6. Use the preview controls to inspect the sequence without launching the campaign.
7. Return to the parent graph and connect Finished to any subsequent logic.

## Event markers

Add an event at a timestamp in the timeline. A corresponding Timeline Event node appears inside the group. Its execution output can connect to any appropriate action or function. Move or rename the marker to update the node; changing the timestamp through the inspector updates the marker. Deleting a marker removes its node and connections as a single undoable edit.

An event fires when playback crosses its timestamp, not only when time exactly equals it. Events at zero execute when playback starts; simultaneous events follow a deterministic order. Use explicit Sequence connections when action order matters.

## Interpolation tracks

Add a value track to create a corresponding Timeline Interpolation node. The track's keyframes determine its current value. Connect the output to a data input and, for state-changing setters, connect the timeline's playback-update execution to the setter as well. A numeric wire alone does not execute a setter.

See [Interpolation and curves](06-curves.md) to edit keyframe times, values and Bézier handles.

## External controls

| Input | Purpose |
| --- | --- |
| Start | Begin playback; while playing, additional Start events are ignored unless restart behavior is enabled. |
| Stop | End playback. |
| Pause / Resume | Suspend or continue advancement. |
| Reset | Return to the initial playback state. |
| Set Time | Seek to a specified time using the timeline's seek policy. |
| Playback Speed | Scale playback progression. |
| Reverse | Change playback direction. |
| Loop | Enable repeated playback. |

| Output | Purpose |
| --- | --- |
| Started / Stopped | Playback lifecycle events. |
| Paused / Resumed | Pause lifecycle events. |
| Finished / Looped | Completion or loop boundary events. |
| Playing | Whether playback is active. |
| Current Time / Duration / Progress | Playback data; Progress is normalized to 0–1. |

Expose custom sockets on the group when outside graphs need to supply parameters or consume interpolated values. Each Timeline instance has its own playback state.

## Example: boss introduction

| Time | Event or track |
| --- | --- |
| 0 s | Disable player input, disable normal camera following. |
| 0–2 s | Interpolate camera position toward the boss. |
| 2 s | Display dialogue and pause the timeline. |
| Dialogue completed | Resume the same timeline through the dialogue completion event. |
| 3 s | Play roar and shake the camera. |
| 3–5 s | Interpolate the camera back toward the player. |
| 5 s | Restore camera following and input. |
| Finished | Activate the boss encounter in the parent graph. |

The timestamps represent timeline time: dialogue pauses do not consume the scheduled interval. Connect dialogue completion to Resume and ensure that its event handler continues to run while the playhead is paused.

For a skippable sequence, connect an explicit skip path that applies required final gameplay state (input restored, camera reset, encounter enabled) without replaying every sound or effect. Do not assume reverse playback automatically undoes state-changing operations.

## Preview

Open the Timeline group and press Play in its panel. Scrub, pause or step through the sequence while inspecting the world viewport. Stop to discard temporary simulation changes. See [Playtesting and debugging](07-playtesting.md).
