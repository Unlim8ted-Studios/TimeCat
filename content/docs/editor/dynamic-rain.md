# Dynamic rain

Add **DynamicRain** from Add Objects. Its rectangle is the rain source; water can flow throughout the owning room. Resize the source to cover a ceiling or a small leak.

- **Rain rate:** emission per unit of source width per second.
- **Layers:** maximum supported water depth, in world grid units. Set zero for rain without accumulation.
- **Room contained:** disable to allow water to cross into neighboring rooms and drain below the world.
- **Lifetime:** seconds before water evaporates, including trapped pools.
- **Max cells:** simulation budget; capped at 4096. Default 1200.
- **Drag:** resistance applied to the cat and loose boxes in pooled water.
- **Color / timelines:** appearance and where rain exists.

Water accelerates through openings and spreads sideways on impact. Room-contained water drains at the room boundary; uncontained water continues across rooms. Overflow beyond the Layers limit dissipates. Pools deep enough activate swimming. Past and present have separate fluid states. The solver runs at 20 Hz and draws only visible cells.
