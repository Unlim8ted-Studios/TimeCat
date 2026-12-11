# Spider pursuit authoring

The **Mechanical Spider Fight 1** checkpoint opens the encounter in November 12. Its level file is `content/levels/level8.timecat`. Open the **Spider pursuit** cutscene definition on that level's graph to edit its choreography.

The encounter stays playable through the reveal, attacks, wall breach, lift, tunnel, ascent and final machinery. Only death recovery and the rat's conversation use the normal control locks.

## Route

1. Bait a cat-directed attack near the TimeBox wall so its follow-through accidentally breaches it.
2. Carry the TimeBox into November 11 and leave it on the lift's box-only plate. Ride the right edge of the piston down, clear of its shaft.
3. Switch to November 12 at the bottom. The dirt tunnel exists here; acid advances from behind and ceiling strikes lock their target before landing.
4. Jump into the fans' updrafts and climb the staggered ledges while the spider breaks through the wall.
5. In the upper chamber, bait acid onto the corroded brace, a leg strike onto the live conduit, and a slam onto the pressure reservoir. Each failure changes the machinery rather than reducing a boss health bar.
6. The spider breaks free and escapes. The rat arrives to discuss the missing component, then the outgoing passage opens.

## Graph organization

- `BossTrigger` volumes control route progression and destruction. The original spatial progression is disabled while `external_triggers` is enabled.
- `begin_attack`, `resolve_attack` and `check_strike_hit` handle warnings, locked targets, environmental consequences and damage.
- `choreograph` moves the spider and supplies offsets to its surface-contact rig.
- `update_camera` controls route-specific framing and smooth camera motion.
- `draw_acid` and `draw_overlay` draw the tunnel flow, acid attacks and impact dust.
- `reset` restores the encounter's barriers, machinery and progression. Entering another room does not reset it.

Machine targets reference the placed solids by ID, so their hit locations follow those objects. Route thresholds and camera composition are named values relative to the room's left edge and floor; edit those nodes if changing the route's dimensions.

`LaboratoryFixture` is a reusable scenery entity with brace, conduit and pressure-reservoir artwork. Its `anchor_id` links its visibility to the corresponding solid. The collision and artwork remain independently editable objects.

The spider's leg artwork consumes planted world-space feet from the generic `animation.surface_feet` capability. Contacts are recalculated when a foot takes a step, rather than ray marching all eight legs every frame. Camera movement never changes the planted positions.

Near misses briefly slow simulation while input continues to be sampled every frame. A short real-time cooldown prevents repeated slow-motion triggers. Wall jumps also retain the last climbable wall direction for 140 milliseconds after the cat turns away; jumping consumes that grace period.


## Editable encounter triggers

Place **BossTrigger** from the object list. Resize its rectangle to choose where the player activates it, then choose an **Action** in the inspector. Triggers can exist on either date, run once, and wait for a named **Required state** (blank accepts any state; comma-separated names accept several).

The current boss room contains separate volumes for the reveal, wall attempt, successful breach, shaft, tunnel, acid, climb, wall burst and final chamber. Move these to match your route. **Start breaking wall** starts cat-directed attacks without permitting destruction. **Break wall** arms collateral damage; only an attack whose follow-through physically crosses the wall can break it. **Target** is the placed object's ID. Missing optional targets are safe to remove.

Additional actions include **Enable attacks**, **Disable attacks**, **Stab**, **Slam**, **Spit acid**, **Claw**, and **Escape**. Disable automatic attacks when scripting individual strikes. The spider is visible and can attack on both dates. Its climbing movement is limited to 8 world units per second. Stabs extend one of its existing jointed legs to the locked target, then retract it.

## Elevators

Place **Elevator** from the object list. The cabin contains a solid floor, roof, back wall and closing safety door. Its track and artwork change between November 11 and November 12. Select it and drag the **Start** and **End** handles to edit its route; moving the whole entity moves both endpoints. Width and height set the cabin size.

**Auto start** departs when the cat enters. **Close on enter** can close the door without departing when Auto start is off; press **E** inside to depart manually. A connected **signal** input also starts a trip on its rising edge. The door closes before departure, opens on arrival, and a fresh entry or input starts the return trip. Speed, door duration, departure delay and starting endpoint are editable. Riders and loose boxes travel with the cabin. An obstruction stops it and reopens the door. Respawning resets it.

## Terrain and framing

Ledges expose a **Timelines** selector, including older ledges without an explicit timeline field. Rough tunnels expose **Fill polygon**: enable it to fill the complete dirt polygon outside the tunnel opening, including regions beyond the original tunnel rectangle. Leave it off to retain the original cropped dirt strips.

Camera triggers expose independent **Affect x** and **Affect y** switches. With **Affect position** enabled, these select which axes the target rectangle locks; the other axis continues following the cat. They also control the corresponding offset when using relative framing. Size and shake retain their own switches.


## Tunnel and climb choreography

These are separate sequences, controlled by separate volumes:

1. **Enter shaft / Start tunnel**: the spider reaches toward the actual tunnel opening and claws into it with a jointed leg.
2. **Start acid**: the camera first frames the mouth and opening while retaining player control. After a short lead-in, the spider pours acid into the tunnel. The pool follows the authored tunnel floor and advances toward the cat.
3. During the tunnel run, ceiling stabs alternate between the cat's last position and a short velocity prediction. The target locks during the warning. The body and striking leg visibly draw back before the real leg extends down. The framing leaves room above the cat to see it coming.
4. **Attempt climb wall** (also the Start climb action): the spider pounds the selected boundary from outside. This does not destroy it or begin the climbing pursuit.
5. **Burst wall**: a separate higher volume cues the successful impact. It cuts an opening into the selected wall, preserving the wall above and below it, then releases the spider to climb behind the cat. Reset restores the wall and clears temporary fragments.

The TimeBox wall uses its own **Start breaking wall** and **Break wall** volumes. Its connected limb follow-through and full-height destruction debris make the accidental impact visible. These volumes are independent of the later climbing breach.


The climb attempt locks the spider's height at the breach point: it cannot follow the cat upward while the wall is intact. The successful breach adds two precursor impacts, a full-speed smash, stronger shake, dust and outward-flying chunks, then a short lunge through the opening before climbing begins. Slow motion is reserved for incoming limb strikes passing close to the cat: it starts just before contact, lasts 0.55 real seconds at 30% simulation speed, retains control, and has a cooldown. Wall-breaking attacks do not trigger it.


### TimeBox breach and attack readability

Before the TimeBox wall breaks, the spider repositions around the cat and aims at the cat. **Start breaking wall** starts this attack phase; **Break wall** arms collateral destruction instead of forcing a wall-directed slam. The cat must draw a strike close enough that its follow-through crosses the wall. Distant or vertically unrelated attacks cannot destroy it. The later climb breach remains an intentional attempt to get through the barrier.

Attacks have no target rings, pre-impact ground cracks or target-location debris warnings. Read the spider itself: its body lowers and turns, its weight shifts back and its striking leg draws upward toward its body before extending, following through and recovering. Slow motion remains tied to close incoming strikes.


### Timed camera triggers

**Disable after** is the number of seconds after first entering the trigger before its effect expires. Zero means unlimited. Expiration smoothly restores normal framing using the transition duration (with a short minimum fade even for instant-entry triggers), including latched triggers. An overlapping active trigger can take over instead. Expired triggers stay inactive until respawn or a scene reload; leaving and re-entering does not restart them.

Checkpoint background changes crossfade for 0.7 seconds using world-aligned background pixels. Foreground objects are drawn afterward and do not ghost. Changing dates retains the usual immediate timeline switch.

Spider damage now intersects the actual visible hip/knee/tip chain. Open-room strikes reach the locked aim point before following through toward a wall. The starting room's solids constrain the spider's torso and planted contacts, including the ceiling. The climb breach is raised above the tunnel roof before the attempt, then remains fixed until it opens.
