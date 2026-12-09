# Spider pursuit authoring

The **Mechanical Spider Fight 1** checkpoint opens the encounter in November 12. Its level file is `content/levels/level8.timecat`. Open the **Spider pursuit** cutscene definition on that level's graph to edit its choreography.

The encounter stays playable through the reveal, attacks, wall breach, lift, tunnel, ascent and final machinery. Only death recovery and the rat's conversation use the normal control locks.

## Route

1. Bait a telegraphed strike onto the slippery, cracked wall to reach the TimeBox.
2. Carry the TimeBox into November 11 and leave it on the lift's box-only plate. Ride the right edge of the piston down, clear of its shaft.
3. Switch to November 12 at the bottom. The dirt tunnel exists here; acid advances from behind and ceiling strikes lock their target before landing.
4. Jump into the fans' updrafts and climb the staggered ledges while the spider breaks through the wall.
5. In the upper chamber, bait acid onto the corroded brace, a leg strike onto the live conduit, and a slam onto the pressure reservoir. Each failure changes the machinery rather than reducing a boss health bar.
6. The spider breaks free and escapes. The rat arrives to discuss the missing component, then the outgoing passage opens.

## Graph organization

- `stage_*` graphs handle spatial progression and one-time destruction.
- `begin_attack`, `resolve_attack` and `check_strike_hit` handle warnings, locked targets, environmental consequences and damage.
- `choreograph` moves the spider and supplies offsets to its surface-contact rig.
- `update_camera` controls route-specific framing and smooth camera motion.
- `draw_acid` and `draw_overlay` draw the tunnel flow and world-space strike warnings.
- `reset` restores the encounter's barriers, machinery and progression. Entering another room does not reset it.

Machine targets reference the placed solids by ID, so their hit locations follow those objects. Route thresholds and camera composition are named values relative to the room's left edge and floor; edit those nodes if changing the route's dimensions.

`LaboratoryFixture` is a reusable scenery entity with brace, conduit and pressure-reservoir artwork. Its `anchor_id` links its visibility to the corresponding solid. The collision and artwork remain independently editable objects.

The spider's leg artwork consumes planted world-space feet from the generic `animation.surface_feet` capability. Contacts are recalculated when a foot takes a step, rather than ray marching all eight legs every frame. Camera movement never changes the planted positions.

Near misses briefly slow simulation while input continues to be sampled every frame. A short real-time cooldown prevents repeated slow-motion triggers. Wall jumps also retain the last climbable wall direction for 140 milliseconds after the cat turns away; jumping consumes that grace period.
