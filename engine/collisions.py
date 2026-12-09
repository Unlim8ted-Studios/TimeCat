"""Terrain collision queries and small, swept movement steps."""

import math
from dataclasses import dataclass


@dataclass
class MotionResult:
    grounded: bool = False
    wall_hit: bool = False


def date_active(game,solid):
    dates=getattr(solid,'timelines',None)
    timeline=getattr(getattr(game,'dungeon',None),'timeline',None)
    return dates is None or timeline is None or timeline in dates


def nearby_solids(game, x, width):
    """Index fixed horizontal extents; moving actors are checked every query."""
    solids = getattr(game, "solids", [])
    index = getattr(game, "_solid_index", None)
    if index is None or index[0] is not solids or index[1] != len(solids):
        buckets, dynamic = {}, []
        for solid in solids:
            if type(solid).__name__ in ("DungeonBlock", "TimelineBlock", "Door"):
                for cell in range(
                    math.floor(solid.x / 32),
                    math.floor((solid.x + solid.width) / 32) + 1,
                ):
                    buckets.setdefault(cell, []).append(solid)
            else:
                dynamic.append(solid)
        index = (solids, len(solids), buckets, dynamic)
        game._solid_index = index
    seen = set()
    for cell in range(math.floor(x / 32), math.floor((x + width) / 32) + 1):
        for solid in index[2].get(cell, ()):
            if solid not in seen:
                seen.add(solid)
                from engine.level_regions import resident
                if resident(game,solid) and date_active(game,solid):yield solid
    from engine.piston_collision import collision_parts
    for solid in index[3]:
        from engine.level_regions import resident
        if not resident(game,solid) or not date_active(game,solid):continue
        if type(solid).__name__=="Piston":
            # The shaft stays between the fixed base and moving head. Avoid
            # expanding remote pistons for every wall probe or plate query.
            left=min(solid.x,solid.anchor_x+7)-25
            right=max(solid.x+solid.width,solid.anchor_x+7)+25
            if x+width<left or x>right:continue
        yield from collision_parts(solid)


def support_height(game, x, width, maximum_y=None):
    inset = min(0.15, width / 4)
    left, right = x + inset, x + width - inset
    positions = [left, (left + right) / 2, right]
    for terrain in game.terrain:
        from engine.level_regions import resident
        if not resident(game,terrain):continue
        positions.extend(
            point_x for point_x, _ in terrain.points if left <= point_x <= right
        )
    heights = [game.surface(position) for position in positions]
    heights.extend(
        solid.y + solid.height
        for solid in nearby_solids(game, x, width)
        if not solid.dead
        and not hasattr(solid, "surface_height")
        and getattr(solid, "enabled", True)
        and not getattr(solid, "carried", False)
        and x + width - inset > solid.x
        and x + inset < solid.x + solid.width
    )
    for solid in nearby_solids(game, x, width):
        if hasattr(solid, "surface_height") and not solid.dead and getattr(solid, "enabled", True):
            heights.extend(value for position in positions if (value := solid.surface_height(position,maximum_y) if getattr(solid,"polygon_points",None) else solid.surface_height(position)) is not None)
    if maximum_y is not None:
        heights = [
            height for height in heights if height is not None and height <= maximum_y
        ]
    return max((height for height in heights if height is not None), default=None)


def overlap_depth(game, x, y, width, height, foot_clearance=0.6):
    """Measure solid overlap across the body, including ragged cliff edges."""
    depth = 0
    for solid in nearby_solids(game, x, width):
        if hasattr(solid, "body_overlap"):
            if not solid.dead and getattr(solid, "enabled", True):
                depth = max(depth, solid.body_overlap(x, y, width, height, min(foot_clearance, height / 2)))
            continue
        if (
            not solid.dead
            and getattr(solid, "enabled", True)
            and not getattr(solid, "carried", False)
            and y + min(foot_clearance, height / 2) < solid.y + solid.height
            and y + height - 0.02 > solid.y
        ):
            depth = max(depth, min(x + width, solid.x + solid.width) - max(x, solid.x))
    for terrain in game.terrain:
        from engine.level_regions import resident
        if not resident(game,terrain):continue
        if x + width <= terrain.x or x >= terrain.x + terrain.width:
            continue
        bottom = max(y + min(foot_clearance, height / 2), terrain.bottom)
        top = min(y + height - 0.02, max(point[1] for point in terrain.points) - 0.02)
        if top < bottom:
            continue
        steps = max(1, math.ceil((top - bottom) / 0.4))
        for index in range(steps + 1):
            sample_y = bottom + (top - bottom) * index / steps
            for left, right in terrain_spans(game,terrain,sample_y):
                depth = max(depth, min(x + width, right) - max(x, left))
    return max(0, depth)


def terrain_spans(game,terrain,y):
    """Share identical slice queries across swept probes in one simulation tick.

    A clipped actor's binary collision search otherwise reevaluates the same
    authored terrain graph hundreds of times. Geometry edits invalidate this
    cache immediately, including edits made without advancing the game clock.
    """
    if getattr(game,'_timecat_debug_enabled',False):return tuple(terrain.spans(y))
    stamp=(getattr(game,'elapsed_time',None),tuple(tuple(p) for p in terrain.points),terrain.bottom,getattr(terrain,'roughness',None))
    cached=getattr(terrain,'_collision_spans_cache',None)
    if cached is None or cached[0]!=stamp:
        cached=(stamp,{});terrain._collision_spans_cache=cached
    if y not in cached[1]:cached[1][y]=tuple(terrain.spans(y))
    return cached[1][y]


def horizontal_limit(game, entity, delta_x):
    if not delta_x:
        return 0
    original_depth = overlap_depth(
        game, entity.x, entity.y, entity.width, entity.height
    )
    target_depth = overlap_depth(
        game, entity.x + delta_x, entity.y, entity.width, entity.height
    )
    if target_depth <= original_depth + 1e-7:
        return delta_x
    low, high = 0.0, 1.0
    for _ in range(12):
        fraction = (low + high) / 2
        depth = overlap_depth(
            game, entity.x + delta_x * fraction, entity.y, entity.width, entity.height
        )
        if depth <= original_depth + 1e-7:
            low = fraction
        else:
            high = fraction
    return delta_x * low


def move_on_terrain(game, entity, delta_x, delta_y, follow_ground=False):
    """Sweep in subpixel steps, resolve axes, and follow walkable slopes."""
    result = MotionResult()
    steps = max(1, math.ceil(max(abs(delta_x), abs(delta_y)) / 0.4))
    step_x, step_y = delta_x / steps, delta_y / steps
    for _ in range(steps):
        previous_y = entity.y
        allowed_x = horizontal_limit(game, entity, step_x)
        if abs(allowed_x - step_x) > 1e-5:
            result.wall_hit = True
            entity.velocity_x = 0
        entity.x += allowed_x

        floor = support_height(game, entity.x, entity.width, entity.y + 0.65)
        if (
            follow_ground
            and entity.velocity_y <= 0
            and floor is not None
            and abs(floor - entity.y) <= 0.65
        ):
            entity.y = floor
            previous_y = floor
        entity.y += step_y
        # Horizontal movement permits shallow foot clearance on slopes.
        # Landing must resolve that same clearance, or the feet can remain
        # just below the rising surface and miss every subsequent sweep.
        if (
            step_y <= 0
            and floor is not None
            and previous_y >= floor - 0.65
            and entity.y <= floor
        ):
            entity.y = floor
            entity.velocity_y = 0
            result.grounded = True
        elif step_y > 0:
            # Height-field terrain has a solid underside at terrain.bottom.
            previous_head = previous_y + entity.height
            for terrain in game.terrain:
                from engine.level_regions import resident
                if not resident(game,terrain):continue
                if (
                    previous_head <= terrain.bottom
                    and entity.y + entity.height >= terrain.bottom
                ):
                    if any(
                        entity.x + entity.width > left and entity.x < right
                        for left, right in terrain.spans(terrain.bottom)
                    ):
                        entity.y = terrain.bottom - entity.height
                        entity.velocity_y = 0
            for solid in nearby_solids(game, entity.x, entity.width):
                if getattr(solid,'polygon_points',None):
                    if not solid.dead and getattr(solid,'enabled',True):
                        ceiling=solid.ceiling_height(entity.x,entity.width,previous_head,entity.y+entity.height)
                        if ceiling is not None:entity.y=min(entity.y,ceiling-entity.height);entity.velocity_y=0
                    continue
                if (
                    not solid.dead
                    and getattr(solid, "enabled", True)
                    and not getattr(solid, "carried", False)
                    and previous_head <= solid.y
                    and entity.y + entity.height >= solid.y
                ):
                    if (
                        entity.x + entity.width > solid.x
                        and entity.x < solid.x + solid.width
                    ):
                        entity.y = min(entity.y, solid.y - entity.height)
                        entity.velocity_y = 0
        floor = support_height(game, entity.x, entity.width, entity.y + 0.65)
        result.grounded = (
            floor is not None
            and abs(entity.y - floor) < 0.04
            and entity.velocity_y <= 0
        )
    entity.x = max(
        getattr(game, "world_left", 0), min(getattr(game, "world_right", 865)-entity.width, entity.x)
    )
    return result
