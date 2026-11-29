"""Shared puzzle simulation, carrying, circuits, timeline state, and dialogue."""

import math
from entities import (
    Box,
    Door,
    Piston,
    SwingingPlatform,
    TimelineBlock,
    PressurePlate,
    Wire,
)
from helpers import PAST, PRESENT, BOTH, overlaps
from collisions import support_height, overlap_depth


class PuzzleWorld:
    def __init__(self, scene, game):
        self.scene, self.game = scene, game
        self.blocks, self.boxes, self.doors, self.wires, self.pistons, self.swings = (
            [],
            [],
            [],
            [],
            [],
            [],
        )
        self.plates = {}
        self.level_objects = {}
        self.external_signals = {}
        self.carried = None
        self.message = ""

    @property
    def timeline(self):
        return self.scene.timeline

    def add(self, item):
        self.game.add(item)
        if isinstance(item, Door):
            self.doors.append(item)
        elif isinstance(item, Piston):
            self.pistons.append(item)
        elif isinstance(item, SwingingPlatform):
            self.swings.append(item)
        elif isinstance(item, TimelineBlock):
            self.blocks.append(item)
        elif isinstance(item, Box):
            self.boxes.append(item)
        elif isinstance(item, PressurePlate):
            if item.name in self.plates:
                raise ValueError("Duplicate pressure plate: " + item.name)
            self.plates[item.name] = item
        elif isinstance(item, Wire):
            self.wires.append(item)
        return item

    def block(self, x, y, width, height, timelines=BOTH):
        return self.add(TimelineBlock(self, x, y, width, height, timelines))

    def box(self, x, y, **settings):
        return self.add(Box(self, x, y, **settings))

    def plate(self, name, x, y, timelines=BOTH):
        return self.add(PressurePlate(self, name, x, y, timelines))

    def door(
        self,
        x,
        y,
        inputs=(),
        timelines=BOTH,
        ceiling=29,
        latch=False,
        sealed_when_absent=False,
    ):
        door = self.add(Door(self, x, y, inputs, timelines, latch))
        self.block(x, y + 7, 5, ceiling - 7)
        if sealed_when_absent:
            self.block(x, y, 5, 7, tuple(t for t in BOTH if t not in timelines))
        for source in inputs:
            self.add(
                Wire(
                    self,
                    source,
                    door,
                    tuple(t for t in timelines if t in self.plates[source].timelines),
                )
            )
        return door

    def signal(self, name):
        return (
            self.plates[name].pressed
            if name in self.plates
            else self.external_signals.get(name, False)
        )

    def floor_below(self, box, maximum_y):
        enabled = box.enabled
        box.enabled = False
        floor = support_height(self.game, box.x, box.width, maximum_y)
        box.enabled = enabled
        return floor

    def refresh(self):
        for plate in self.plates.values():
            plate.sample(self.game)
        for door in self.doors:
            door.evaluate(self.game)

    def switch(self):
        if not self.scene.can_time_travel():
            self.message = "Time will not shift in this room."
            return False
        game = self.game
        target = PRESENT if self.timeline == PAST else PAST
        old_timeline = self.timeline
        piston_positions = [
            (piston, piston.x, piston.y, piston.enabled) for piston in self.pistons
        ]
        saved = [(box, box.x, box.y, box.enabled, box.timeline) for box in self.boxes]
        old_states = [(block, block.enabled) for block in self.blocks + self.doors]
        old_power = [(door, door.powered, dict(door.latched)) for door in self.doors]
        self.scene.timeline = target
        for block in self.blocks:
            block.enabled = target in block.timelines
        for box in self.boxes:
            if box.timebox:
                if box.carried:
                    box.timeline = target
                box.enabled = box.timeline == target
            else:
                box.x, box.y = box.positions[PAST if target == PRESENT else target]
                box.enabled = True
                floor = self.floor_below(box, box.y + 0.1)
                if floor is not None:
                    box.y = floor
        self.refresh()
        for piston in self.pistons:
            piston.enabled = target in piston.timelines
            piston.x, piston.y = piston.target_pose()
        # Test the target's closed doors even if the safety interlock held them open.
        blocked = any(
            block.enabled and overlaps(game.player, block) for block in self.blocks
        )
        blocked = blocked or any(
            piston.enabled and overlaps(game.player, piston) for piston in self.pistons
        )
        blocked = blocked or any(
            target in door.timelines
            and not door.powered
            and overlaps(game.player, door)
            for door in self.doors
        )
        blocked = blocked or any(
            box.enabled
            and not (box.timebox and box.carried)
            and overlaps(game.player, box)
            for box in self.boxes
        )
        if self.carried is not None and self.carried.timebox:
            cube = self.carried
            enabled = cube.enabled
            cube.enabled = False
            blocked = (
                blocked
                or overlap_depth(game, cube.x, cube.y, cube.width, cube.height, 0)
                > 0.01
            )
            cube.enabled = enabled
        if blocked:
            self.scene.timeline = old_timeline
            for piston, x, y, enabled in piston_positions:
                piston.x, piston.y, piston.enabled = x, y, enabled
            for box, x, y, enabled, timeline in saved:
                box.x, box.y, box.enabled, box.timeline = x, y, enabled, timeline
            for block, enabled in old_states:
                block.enabled = enabled
            for door, powered, latched in old_power:
                door.powered, door.latched = powered, latched
            self.refresh()
            self.message = "Move clear before switching."
            return False
        for box in self.boxes:
            if not box.timebox:
                box.carried = False
                box.positions[target] = (box.x, box.y)
        if self.carried is not None and not self.carried.timebox:
            self.carried = None
        for swing in self.swings:
            swing.reset_timeline()
        self.message = ""
        if getattr(self.scene, "chase", None) is not None:
            self.scene.chase.timeline_changed()
        if getattr(self.scene, "finale", None) is not None and self.scene.finale.fight is not None and self.scene.finale.active:
            self.scene.finale.fight.attack_clock = 0
            self.scene.finale.fight.invulnerability = .5
        return True

    def interact(self):
        player = self.game.player
        if self.carried is not None:
            box = self.carried
            self.drop_box()
            return
        nearby = [
            box
            for box in self.boxes
            if box.enabled
            and not box.trapped
            and abs(player.x + 2 - box.x - 2.5) < 9
            and abs(player.y - box.y) < 7
        ]
        if nearby:
            self.carried = min(nearby, key=lambda box: abs(player.x - box.x))
            self.carried.carried = True
            self.message = ""

    def respawn(self, game, checkpoint):
        if self.carried is not None:
            self.carried.carried = False
            self.carried.save()
            self.carried = None
        game.player.x, game.player.y = checkpoint
        game.player.velocity_x = game.player.velocity_y = game.player.tilt = 0
        game.player.grounded = False
        self.message = ""

    def update(self, delta_time):
        if self.game.key_pressed("e"):
            self.interact()
        self.sync_boxes(delta_time)
        self.refresh()
        for plate in self.plates.values():
            plate.travel += ((1 if plate.pressed else 0) - plate.travel) * min(
                1, delta_time * 18
            )
        for door in self.doors:
            door.open_amount += ((1 if door.powered else 0) - door.open_amount) * min(
                1, delta_time * 15
            )
        for piston in self.pistons:
            piston.evaluate(self.game, delta_time)
        for swing in self.swings:
            swing.tick(self.game, delta_time)

    def drop_box(self):
        box = self.carried
        if box is None:
            return
        floor = self.floor_below(box, box.y + 0.1)
        if floor is not None and 0 <= box.y - floor <= 2:
            box.y = floor
        box.carried = False
        box.velocity_x = self.game.player.velocity_x * 0.45
        box.velocity_y = min(10, self.game.player.velocity_y)
        box.save()
        self.carried = None

    def _push_box(self, box, delta_x, visited=None):
        """Propagate a push through a chain, then sweep each box against walls."""
        from collisions import move_on_terrain

        if not delta_x or box.trapped:
            return 0
        visited = set() if visited is None else visited
        if box in visited:
            return 0
        visited.add(box)
        allowed = delta_x
        candidates = sorted(
            (
                other
                for other in self.boxes
                if other is not box
                and other.enabled
                and not other.carried
                and other.y < box.y + box.height - 0.02
                and other.y + other.height > box.y + 0.02
            ),
            key=lambda other: other.x,
            reverse=delta_x < 0,
        )
        for other in candidates:
            gap = (
                other.x - box.x - box.width
                if delta_x > 0
                else box.x - other.x - other.width
            )
            if -0.2 <= gap < abs(allowed):
                needed = math.copysign(abs(allowed) - max(0, gap), allowed)
                moved = self._push_box(other, needed, visited)
                allowed = math.copysign(
                    min(abs(allowed), max(0, gap) + abs(moved)), allowed
                )
        enabled = box.enabled
        box.enabled = False
        start = box.x
        move_on_terrain(self.game, box, allowed, 0)
        box.enabled = enabled
        box.save()
        return box.x - start

    def _unstick_box(self, box):
        from collisions import nearby_solids

        for solid in nearby_solids(self.game, box.x, box.width):
            if (
                solid is box
                or not getattr(solid, "enabled", True)
                or getattr(solid, "carried", False)
            ):
                continue
            if not overlaps(box, solid):
                continue
            choices = [
                (solid.x - box.width - 0.01, box.y),
                (solid.x + solid.width + 0.01, box.y),
                (box.x, solid.y + solid.height + 0.01),
            ]
            choices.sort(
                key=lambda point: abs(point[0] - box.x) + abs(point[1] - box.y)
            )
            enabled = box.enabled
            box.enabled = False
            for x, y in choices:
                if abs(x - box.x) + abs(y - box.y) > 6:
                    continue
                if overlap_depth(self.game, x, y, box.width, box.height, 0) < 0.01:
                    box.x, box.y = x, y
                    break
            box.enabled = enabled

    def sync_boxes(self, delta_time=0):
        from collisions import move_on_terrain

        player = self.game.player
        for box in self.boxes:
            if not box.enabled:
                continue
            active = self.scene.active_data
            if not box.carried:
                owner=getattr(box,"level_id",None)
                if (owner is not None and owner!=active["id"]) or (owner is None and not active["left"]<=box.initial_state[0]<active["right"]):continue
            if box.carried:
                # A blocked held box must not tether the player indefinitely.
                if (
                    math.hypot(box.x + 2.5 - player.x - 2, box.y + 2.5 - player.y - 2)
                    > 13
                ):
                    self.drop_box()
                    continue
                x = player.x + (5 if player.facing_direction > 0 else -6)
                y = player.y + 1
                aim = getattr(self.game.keyboard, "mouse_world", None)
                if aim is not None:
                    dx, dy = aim[0] - player.x - 2, aim[1] - player.y - 2
                    radius = max(1, math.hypot(dx, dy) / 10)
                    x, y = (
                        player.x + 2 + dx / radius - 2.5,
                        player.y + 2 + dy / radius - 2.5,
                    )
                dx, dy = x - box.x, y - box.y
                steps = max(1, math.ceil(max(abs(dx), abs(dy)) / 0.4))
                for _ in range(steps):
                    self._push_box(box, dx / steps)
                    enabled = box.enabled
                    box.enabled = False
                    move_on_terrain(self.game, box, 0, dy / steps)
                    box.enabled = enabled
                box.velocity_x = box.velocity_y = 0
                box.save()
            elif not box.trapped and delta_time > 0:
                self._unstick_box(box)
                box.velocity_y = max(-35, box.velocity_y - 40 * delta_time)
                if abs(box.velocity_x) > 0.05:
                    moved = self._push_box(box, box.velocity_x * delta_time)
                    if abs(moved) < abs(box.velocity_x * delta_time) * 0.5:
                        box.velocity_x = 0
                enabled = box.enabled
                box.enabled = False
                motion = move_on_terrain(self.game, box, 0, box.velocity_y * delta_time)
                box.enabled = enabled
                box.grounded = motion.grounded
                box.velocity_x *= math.exp(-delta_time * (7 if box.grounded else 1.5))
                box.save()

    def reset_level(self, data, timeline):
        ids = {record["id"] for record in data["objects"]}
        if self.carried is not None:
            self.carried.carried = False
            self.carried = None
        self.scene.timeline = timeline
        for box in self.boxes:
            if getattr(box, "editor_id", None) in ids:
                x, y, phase = box.initial_state
                box.positions = {PAST: (x, y), PRESENT: (x, y)}
                box.x, box.y, box.timeline = x, y, phase
                box.velocity_x = box.velocity_y = 0
                box.carried = False
            elif not box.timebox:
                box.x, box.y = box.positions[timeline]
            box.enabled = not box.timebox or box.timeline == timeline
        for door in self.doors:
            if getattr(door, "editor_id", None) in ids:
                door.latched = {PAST: False, PRESENT: False}
                door.open_amount = 0
        for block in self.blocks:
            block.enabled = timeline in block.timelines
        for swing in self.swings:
            if getattr(swing, "editor_id", None) in ids:
                swing.reset_timeline()
        self.refresh()
        for piston in self.pistons:
            piston.enabled = timeline in piston.timelines
            if getattr(piston, "editor_id", None) in ids:
                piston.x, piston.y = piston.target_pose()
        self.message = ""

    def push_boxes(self, player, delta_x):
        if not delta_x:
            return
        for box in self.boxes:
            if not box.enabled or box.carried or box.trapped:
                continue
            near_side = (
                (
                    player.x + player.width <= box.x + 0.3
                    and player.x + player.width + delta_x > box.x
                )
                if delta_x > 0
                else (
                    player.x >= box.x + box.width - 0.3
                    and player.x + delta_x < box.x + box.width
                )
            )
            if (
                near_side
                and player.y + player.height > box.y + 0.02
                and player.y < box.y + box.height - 0.02
            ):
                self._push_box(box, delta_x)

    def hint(self):
        return self.message or (
            "E: put down box | F: switch timeline"
            if self.carried
            else "E: pick up box | F: switch timeline | A/D move | SPACE jump"
        )


class Dialogue:
    def __init__(self, lines, on_finish=None):
        self.lines = lines
        self.index = 0
        self.time = 0.0
        self.revealed = 0
        self.on_finish = on_finish
        self.finished = False

    def update(self, game, delta_time):
        self.time += delta_time
        speaker, text = self.lines[self.index]
        self.revealed = min(len(text), self.revealed + delta_time * getattr(game,"preferences",{}).get("text_speed",42))
        if self.time > 0.18 and any(
            game.key_pressed(key) for key in ("enter", "space", "e")
        ):
            self.time = 0
            if self.revealed < len(text):
                self.revealed = len(text)
            elif self.index + 1 < len(self.lines):
                self.index += 1
                self.revealed = 0
            else:
                self.finished = True
                if self.on_finish is not None:
                    self.on_finish()

    def paragraphs(self):
        speaker, text = self.lines[self.index]
        return [speaker, text[: int(self.revealed)], "Enter / Space: continue"]


class SoftlockWatch:
    """Recover only clear physical traps or irretrievable puzzle objects.

    Being idle, choosing the wrong timeline or pausing to solve a puzzle is safe.
    This deliberately avoids guessing the solution to an arbitrary chamber.
    """

    def __init__(self):
        self.sample_time = 0
        self.blocked_time = 0
        self.last_position = None
        self.context = None
        self.reason = ""

    def enclosed_pocket(self, game):
        """Prove enclosure in both dates, allowing reachable switches to open doors.

        This is a conservative free-flight search: boxes and jump limits cannot
        make a solvable room look trapped. Obstacle edges and interval midpoints
        replace the old fixed-radius grid, so a large sealed room is still found.
        """
        return False
        from bisect import bisect_left, bisect_right
        from collections import deque
        scene,player=game.dungeon,game.player
        if getattr(getattr(scene,"boss",None),"active",False):return False
        data=scene.active_data
        travel=scene.time_unlocked and scene.gap_seen and scene.can_time_travel()
        phases=BOTH if travel else (scene.timeline,)
        left=min(data["left"]-16,player.x-16)
        right=max(data["right"]+16,player.x+player.width+16)
        bottom=min(data["floor"]-40,player.y-32)
        top=max(data["floor"]+64,player.y+player.height+32)
        xs={left,right,player.x};ys={bottom,top,player.y}
        barriers={phase:[] for phase in phases}
        plates=list(scene.puzzles.plates.values())
        for phase in phases:
            for solid in game.solids:
                if solid.dead or isinstance(solid,(Box,Piston,SwingingPlatform)):continue
                if phase not in getattr(solid,"timelines",(scene.timeline,)):continue
                if solid.x+solid.width<left or solid.x-player.width>right or solid.y+solid.height<bottom or solid.y-player.height>top:continue
                if isinstance(solid,Door):
                    if solid.normally_open or solid.latched.get(phase,False):continue
                    if phase==scene.timeline and (solid.powered or not solid.enabled):continue
                elif phase==scene.timeline and not solid.enabled:continue
                barriers[phase].append(solid)
                xs.update((max(left,solid.x-player.width+.02),min(right,solid.x+solid.width-.02)))
                ys.update((max(bottom,solid.y-player.height+.02),min(top,solid.y+solid.height-.02)))
        for plate in plates:
            if left<=plate.x<=right and bottom<=plate.y<=top:
                xs.update((max(left,plate.x+.5-player.width),min(right,plate.x+plate.width-.5)))
                ys.add(plate.y)
        def axis(values):
            values=sorted(values)
            return sorted(set(values)|{(a+b)/2 for a,b in zip(values,values[1:])})
        xs,ys=axis(xs),axis(ys);width=len(xs);height=len(ys)
        start=(xs.index(player.x),ys.index(player.y),scene.timeline)
        opened={phase:set() for phase in phases}
        while True:
            occupied={}
            for phase in phases:
                cells=set()
                for solid in barriers[phase]:
                    if solid in opened[phase]:continue
                    x0=bisect_right(xs,solid.x-player.width+.02);x1=bisect_left(xs,solid.x+solid.width-.02)
                    y0=bisect_right(ys,solid.y-player.height+.02);y1=bisect_left(ys,solid.y+solid.height-.02)
                    for y in range(y0,y1):cells.update(range(y*width+x0,y*width+x1))
                occupied[phase]=cells
            queue=deque([start]);seen={start}
            while queue:
                x,y,phase=queue.popleft()
                if x in (0,width-1) or y in (0,height-1):return False
                candidates=[(x+1,y,phase),(x-1,y,phase),(x,y+1,phase),(x,y-1,phase)]
                if travel:candidates.append((x,y,PRESENT if phase==PAST else PAST))
                for point in candidates:
                    if point not in seen and point[1]*width+point[0] not in occupied[point[2]]:
                        seen.add(point);queue.append(point)
            signals={phase:set() for phase in phases}
            # A box may already hold a remote switch in the other date. Do not
            # require the cat to reach that switch before recognising the exit.
            for phase in phases:
                signals[phase].update(name for name,value in scene.puzzles.external_signals.items() if value)
                for plate in plates:
                    if phase not in getattr(plate,"timelines",BOTH):continue
                    for box in scene.puzzles.boxes:
                        if box.dead or box.carried or (box.timebox and box.timeline!=phase):continue
                        if phase==scene.timeline:
                            if not box.enabled:continue
                            x,y=box.x,box.y
                        elif box.timebox:x,y=box.x,box.y
                        else:x,y=box.positions.get(PAST,box.initial_state[:2])
                        if x+box.width>plate.x+.5 and x<plate.x+plate.width-.5 and y>=plate.y-.9:
                            signals[phase].add(plate.name);break
            for plate in plates:
                for phase in phases:
                    if phase not in getattr(plate,"timelines",BOTH):continue
                    x0=bisect_right(xs,plate.x+.5-player.width);x1=bisect_left(xs,plate.x+plate.width-.5)
                    y0=bisect_left(ys,plate.y-1);y1=bisect_right(ys,plate.y+1)
                    if any((x,y,phase) in seen for y in range(y0,y1) for x in range(x0,x1)):
                        signals[phase].add(plate.name)
            expanded=False
            for phase in phases:
                for solid in barriers[phase]:
                    if not isinstance(solid,Door) or solid in opened[phase]:continue
                    if getattr(solid,"_graph_open",None) is False:continue
                    if signals[phase].intersection((*solid.inputs,*solid.latch_inputs)):
                        opened[phase].add(solid);expanded=True
            if not expanded:return True

    def update(self, game, delta_time):
        return
        self.sample_time += delta_time
        if self.sample_time < 0.25:
            return
        elapsed, self.sample_time = self.sample_time, 0
        scene = game.dungeon
        if scene is None or game.controls_locked or scene.completed or (getattr(scene, "finale", None) is not None and scene.finale.intentional_trap):
            self.blocked_time = 0
            return
        player = game.player
        context=scene.active_data["id"]
        if context!=self.context:
            self.context=context;self.last_position=None;self.blocked_time=0
        position = (player.x, player.y)
        still = (
            self.last_position is not None
            and math.dist(position, self.last_position) < 0.4
        )
        self.last_position = position
        trapped = (
            overlap_depth(game, player.x, player.y, player.width, player.height) > 0.8
            and still
        )
        self.reason="Caught in solid geometry" if trapped else ""
        if not all(math.isfinite(value) for value in position):
            trapped=True;self.reason="Invalid player position"
        data=scene.active_data
        if player.x<game.world_left-20 or player.x>game.world_right+20:
            trapped=True;self.reason="Outside the playable chamber"
        from collisions import horizontal_limit

        nearby_box = any(
            box.enabled
            and not box.trapped
            and abs(box.x - player.x) < 10
            and abs(box.y - player.y) < 8
            for box in scene.puzzles.boxes
        )
        if still and not nearby_box and not scene.can_time_travel():
            trapped |= (
                abs(horizontal_limit(game, player, -0.6)) < 0.02
                and abs(horizontal_limit(game, player, 0.6)) < 0.02
                and overlap_depth(
                    game, player.x, player.y + 0.8, player.width, player.height
                )
                > 0.1
            )
        data = scene.active_data
        for box in scene.puzzles.boxes:
            if not (
                (getattr(box,"level_id",None)==data["id"] if hasattr(box,"level_id") else data["left"] <= box.initial_state[0] < data["right"])
                and box.enabled
                and not box.carried
                and not box.trapped
            ):
                continue
            supports=[solid.y for solid in game.solids if not isinstance(solid,Box) and not getattr(solid,"dead",False) and getattr(solid,"enabled",True) and solid.x+solid.width>=data["left"] and solid.x<=data["right"]]
            lowest=min([data["floor"],*supports])
            lost=not math.isfinite(box.y) or box.y<lowest-15
            lost|=box.x+box.width<data["left"]-15 or box.x>data["right"]+15
            # Ordinary present boxes can be restored by visiting the past.
            past_position=getattr(box,"positions",{}).get(PAST,box.initial_state[:2])
            recoverable=not box.timebox and scene.can_time_travel() and past_position[1]>=lowest-10 and data["left"]-5<=past_position[0]<=data["right"]+5
            if lost and not recoverable:
                trapped=True;self.reason="A required box is out of reach"
        if not trapped and all(math.isfinite(value) for value in position):
            trapped = self.enclosed_pocket(game)
            if trapped:
                self.reason = "Trapped between closed barriers"
        self.blocked_time = self.blocked_time + elapsed if trapped else 0
        if self.blocked_time > 3:
            self.blocked_time = 0
            game.recovery_detail=self.reason or "No physical way forward"
            scene.respawn(game, "softlock")


"""Death, temporal recovery and checkpoint reassembly transitions."""

import math


class RecoverySequence:
    def __init__(self, game, reason, restore):
        self.reason, self.restore = reason, restore
        self.time = 0
        self.restored = self.finished = False
        self.variant = getattr(game, "recovery_count", 0) % 4
        game.recovery_count = getattr(game, "recovery_count", 0) + 1
        self.origin = (game.player.x, game.player.y)
        if not all(math.isfinite(value) for value in self.origin):
            self.origin=tuple(game.dungeon.active_data["checkpoint"])
            game.player.x,game.player.y=self.origin
        self.softlock = reason == "softlock"
        self.detail=getattr(game,"recovery_detail","No physical way forward")
        self.timelapse = None
        if self.softlock:
            from timelapse import TrappedTimelapse
            self.timelapse = TrappedTimelapse(game)
        self.cover_at = self.timelapse.duration if self.softlock else 1.15
        self.duration = self.cover_at + 1.15
        game.player.velocity_x = game.player.velocity_y = 0
        game.dungeon.puzzles.drop_box()

    def update(self, game, delta_time):
        self.time += delta_time
        if self.softlock and not self.restored:
            self.timelapse.update(game, delta_time, min(1, self.time / self.cover_at))
        else:
            game.elapsed_time += delta_time
        if not self.restored:
            player = game.player
            t = min(self.time, 0.9)
            if self.reason == "fall":
                player.y = self.origin[1] - t * t * 9
                player.tilt = t * 2.5
            elif self.reason in ("spikes", "boss", "rat"):
                player.x = self.origin[0] - math.sin(t * 2) * 2
                player.y = self.origin[1] + math.sin(t * math.pi) * 3
                player.tilt = t * (3 if self.variant % 2 else -3)
            elif self.reason == "acid":
                player.tilt = math.sin(t * 25) * 0.3
            if self.time >= self.cover_at:
                if self.timelapse is not None:
                    self.timelapse.restore(game)
                self.restore()
                self.restored = True
                game.player.tilt = 0
                from entities import Tail

                for entity in game.entities:
                    if isinstance(entity, Tail):
                        entity.nodes = entity.previous_nodes = None
                game.camera.x = game.player.x - game.camera.visible_width * 0.36
                game.camera.y = game.player.y - 8
        self.finished = self.time >= self.duration

    def draw(self, game, canvas):
        t = self.time
        if self.softlock and not self.restored:
            self.timelapse.draw(game, canvas, min(1, t / self.cover_at))
        elif not self.restored and self.reason == "acid":
            x, y = self.origin
            for i in range(16):
                canvas.pixel(
                    x + (i * 7 % 9) - 2,
                    y + (i * 3 % 7) + t * 3,
                    (184, 225, 90),
                    max(0, 1 - t),
                )
        fade_in = max(0, min(1, (t - (self.cover_at - 0.55)) / 0.55))
        fade_out = max(0, 1 - (t - self.cover_at) / 1.0)
        fade = fade_out if self.restored else fade_in
        color = (9, 7, 17) if self.variant % 2 else (218, 225, 211)
        canvas.rectangle(
            canvas.x, canvas.y, canvas.world_width, canvas.world_height, color, fade
        )
        if self.restored:
            x, y = game.player.x + 2, game.player.y + 2
            phase = (t - self.cover_at) / 1.15
            if self.variant % 2:
                for i in range(6):
                    angle = i * math.tau / 6 + phase * 5
                    radius = (1 - phase) * 8
                    canvas.line(
                        x + math.cos(angle) * radius,
                        y + math.sin(angle) * radius,
                        x,
                        y,
                        (181, 210, 177),
                        0.35 * (1 - phase),
                    )
            else:
                canvas.circle(x, y, 1 + phase * 8, (180, 207, 177), 0.3 * (1 - phase))


"""Shared level metadata."""

from dataclasses import dataclass
from helpers import PRESENT


@dataclass
class PuzzleLevel:
    name: str
    left: float
    right: float
    floor: float
    checkpoint: tuple
    exit_timeline: str = PRESENT
    exit_y: float = None

    def finished(self, game, timeline):
        return (
            game.player.x > self.right - 10
            and timeline == self.exit_timeline
            and (self.exit_y is None or game.player.y < self.exit_y)
        )


class Chamber:
    """References to the shared objects in one introductory chamber."""

    def __init__(self, scene, data, objects, number):
        from entities import Box, Door, PressurePlate

        self.scene, self.number = scene, number
        self.origin, self.floor = data["left"], data["floor"]
        self.checkpoint = tuple(data["checkpoint"])
        self.box = next(item for item in objects.values() if isinstance(item, Box))
        self.plate = next(
            item for item in objects.values() if isinstance(item, PressurePlate)
        )
        self.door = next(item for item in objects.values() if isinstance(item, Door))
        self.plate_x = self.plate.x

    @property
    def powered(self):
        return self.plate.pressed

    @property
    def has_mechanism(self):
        return self.scene.timeline in self.plate.timelines

    def apply_timeline(self, game):
        self.scene.puzzles.refresh()

    def respawn(self, game):
        self.scene.puzzles.respawn(game, self.checkpoint)

    def hint(self):
        return self.scene.puzzles.hint()




import random
from particles import ParticleSystem
from mechanics import PuzzleWorld
from entities import Collapse, Decoration


class LevelSession:
    def __init__(self, game, handlers, document=None):
        self.chamber_number, self.chamber = 1, None
        self.room_time = 0
        self.popup = False
        self.popup_reason = ""
        self.completed = False
        self.checkpoint_x = 8
        self.timeline = "moss"
        self.switch_blocked = False
        self.dialogue = None
        self.initialize_intro()
        self.initialize_archive()
        self.level_entries = {}
        self.puzzles = PuzzleWorld(self, game)
        from editor.level_data import read_document

        document = read_document() if document is None else document
        self.layout = [section for section in document["levels"] if section.get("scene") != "origin"]
        present_ids = {section["id"] for section in self.layout}
        handlers = {name: handler for name, handler in handlers.items() if name in present_ids}
        self.handlers = handlers
        self.chambers = {}
        self.levels = []
        for index, (identifier, handler) in enumerate(handlers.items()):
            model = handler.build(self, document)
            if model is not None:
                if index in (1, 2):
                    self.chambers[index + 1] = model
                else:
                    self.levels.append(model)
        known = set(handlers)
        from editor.level_data import load_level
        from mechanics import PuzzleLevel

        for data in self.layout:
            if data["id"] not in known:
                load_level(self.puzzles, document, data["id"])
                self.levels.append(
                    PuzzleLevel(
                        data["name"],
                        data["left"],
                        data["right"],
                        data["floor"],
                        tuple(data["checkpoint"]),
                        data.get("exit_timeline", "moss"),
                    )
                )
        self.level = None
        self.active_data = self.layout[0]
        self.decorations = [
            item for item in game.entities if isinstance(item, Decoration)
        ]
        self.collapses = [item for item in game.entities if isinstance(item, Collapse)]
        game.world_left = min(data["left"] for data in self.layout)
        game.world_right = max(data["right"] for data in self.layout)
        self.puzzles.refresh()
        from story_chase import ChaseStory
        self.chase = ChaseStory(self, game, document)
        from story_finale import FinaleStory
        self.finale = FinaleStory(self, game)
        for handler in handlers.values():
            if hasattr(handler, "add_effects"):
                handler.add_effects(self, game)

    @property
    def story_locked(self):
        return (getattr(self, "finale", None) is not None and self.finale.locked) or (getattr(self, "chase", None) is not None and self.chase.locked) or any(
            handler.locked(self)
            for handler in self.handlers.values()
            if hasattr(handler, "locked")
        )

    def locate(self, game):
        previous = self.active_data
        from helpers import section_bounds

        matches = []
        for data in self.layout:
            left, bottom, right, top = section_bounds(data)
            if left <= game.player.x < right and bottom - 6 <= game.player.y <= top + 6:
                matches.append(data)
        if matches:
            self.active_data = min(
                matches,
                key=lambda data: (
                    abs(game.player.y - data["floor"]),
                    data is not previous,
                ),
            )
        data = self.active_data
        self.level_entries.setdefault(data["id"], self.timeline)
        self.level = next(
            (
                level
                for level in self.levels
                if level.left == data["left"]
                and level.right == data["right"]
                and level.floor == data["floor"]
            ),
            None,
        )
        self.chamber = self.chambers.get(
            {"collapsed_light": 2, "past_gate": 3}.get(data["id"])
        )
        if self.level is not None:
            self.chamber_number = 4 + self.levels.index(self.level)
        elif self.chamber is not None:
            self.chamber_number = self.chamber.number
        else:
            self.chamber_number = 1

    def reset_current_level(self, game):
        data = self.active_data
        timeline = self.level_entries.get(data["id"], "moss")
        self.puzzles.respawn(game, tuple(data["checkpoint"]))
        self.puzzles.reset_level(data, timeline)
        ids = {record["id"] for record in data["objects"]}
        for item in self.collapses:
            if getattr(item, "editor_id", None) in ids:
                item.reset()
        for item in self.decorations:
            if getattr(item, "editor_id", None) in ids:
                item.collected = False
                item.bend = item.bend_velocity = 0
        self.dialogue = None
        self.popup = False
        self.completed = False
        handler = self.handlers.get(data["id"])
        if handler and hasattr(handler, "reset"):
            handler.reset(self, game)
        from entities import WebStrand

        for entity in game.entities:
            if (
                isinstance(entity, WebStrand)
                and getattr(entity, "editor_id", None) in ids
            ):
                entity.broken = False
        game.camera.shake_time = 0
        self.puzzles.refresh()

    def respawn(self, game, reason="fall"):
        if game.recovery is None:
            from content.graph import emit_event
            emit_event(self, game, "death", payload={"reason": reason})
            from mechanics import RecoverySequence

            game.recovery = RecoverySequence(
                game, reason, lambda: self.reset_current_level(game)
            )

    def can_time_travel(self):
        if getattr(self,'node_time_locked',False):return False
        if getattr(self, "finale", None) is not None and not self.finale.can_time_travel():
            return False
        handler = self.handlers.get(self.active_data["id"])
        return (
            not (
                handler
                and hasattr(handler, "can_time_travel")
                and not handler.can_time_travel(self)
            )
            and not self.boss.temporal_lock
        )

    def switch_timeline(self, game):
        if not self.can_time_travel():
            self.puzzles.message = "Time will not shift in this room."
            return False
        if not self.time_unlocked or not self.gap_seen:
            self.switch_blocked = True
            return False
        result = self.puzzles.switch()
        if result and self.boss.active:
            self.boss.timeline_changed()
        if result:
            from content.graph import emit_event
            emit_event(self, game, "time_travel", payload={"timeline": self.timeline})
        self.switch_blocked = not result
        return result

    def update(self, game, delta_time):
        if game.stage == "awakening":
            if self.arrival is not None:
                self.arrival.update(game, delta_time)
            return
        self.locate(game)
        if self.finale.update(delta_time):
            return
        if self.chase.update(delta_time):
            return
        from content.graph import emit_event
        if getattr(self, "_graph_level", None) != self.active_data["id"]:
            self._graph_level = self.active_data["id"]
            emit_event(self, game, "initialize")
        emit_event(self, game, "update", delta_time)
        self.room_time += delta_time
        handler = self.handlers.get(self.active_data["id"])
        if handler and hasattr(handler, "before_update"):
            handler.before_update(self, game, delta_time)
        if game.key_pressed("r"):
            if self.completed:
                game.reset()
            else:
                self.respawn(game, "restart")
            return
        if self.dialogue is not None:
            self.dialogue.update(game, delta_time)
            if self.dialogue.finished:
                self.dialogue = None
                self.popup = False
            return
        if self.popup:
            if handler and hasattr(handler, "popup"):
                handler.popup(self, game)
            elif game.key_pressed("enter") or game.key_pressed("f"):
                self.popup = False
            return
        if self.acquiring:
            self.update_button_eating(game, delta_time)
            return
        self.update_equipment(game)
        if (
            handler
            and hasattr(handler, "update")
            and handler.update(self, game, delta_time)
        ):
            return
        if self.button_eaten and (game.key_pressed("f") or game.key_pressed("q")):
            self.switch_timeline(game)
        self.puzzles.update(delta_time)
        if handler and hasattr(handler, "after_update"):
            handler.after_update(self, game, delta_time)
        if game.player.y < self.active_data["floor"] - 50:
            self.respawn(game, "fall")

    def enter_chamber(self, game, number):
        """Explicit testing checkpoint; normal transitions never teleport."""
        self.chamber_number, self.chamber = number, self.chambers[number]
        self.time_unlocked = self.power_hint_shown = self.gap_seen = True
        self.rat_spoken = True
        self.puzzles.external_signals["rat_lever"] = True
        self.chamber.respawn(game)
        self.locate(game)

    def preview_level(self, game, name):
        self.button_eaten = self.button.eaten = self.time_unlocked = (
            self.power_hint_shown
        ) = self.gap_seen = self.rat_spoken = True
        self.puzzles.external_signals["rat_lever"] = True
        self.rat.sleeping = False
        names = {"restoration": 0, "timebox": 1, "archive": 2, "boss": 3}
        if name in names:
            self.level = self.levels[names[name]]
        else:
            data = next(data for data in self.layout if data["id"] == name)
            self.level = next(
                level for level in self.levels if level.left == data["left"]
            )

        game.enter_stage("dungeon")
        self.puzzles.respawn(game, self.level.checkpoint)
        self.locate(game)
        game.camera.x = game.player.x - game.camera.visible_width * 0.36
        game.camera.y = game.player.y - game.camera.visible_height * 0.35

    def draw_background(self, game, canvas):
        handler = self.handlers.get(self.active_data["id"])
        if not self.boss.active:
            from render import draw_dungeon_materials

            draw_dungeon_materials(self, game, canvas)
        if handler and hasattr(handler, "draw_background"):
            handler.draw_background(self, game, canvas)
        callback = getattr(handler, "timecat_graph_draw", None)
        if callback: callback(self, game, 0, canvas=canvas)
        self.finale.draw_background(canvas)

    def draw_overlay(self, game, canvas):
        handler = self.handlers.get(self.active_data["id"])
        if handler and hasattr(handler, "draw_overlay"):
            handler.draw_overlay(self, game, canvas)
        self.chase.draw_overlay(canvas)
        self.finale.draw_overlay(canvas)

    def popup_text(self):
        if self.dialogue is not None:
            return self.dialogue.paragraphs()
        handler = self.handlers.get(self.active_data["id"])
        return (
            handler.popup_text(self)
            if handler and hasattr(handler, "popup_text")
            else self.handlers[self.layout[0]["id"]].popup_text(self)
        )

    def hint(self):
        if getattr(self, "finale", None) is not None and self.finale.active:
            return self.finale.hint()
        if self.acquiring or self.popup or self.story_locked:
            return ""
        if self.completed:
            return "END OF CURRENT PROTOTYPE | R: return to the forest"
        handler = self.handlers.get(self.active_data["id"])
        if handler and hasattr(handler, "hint"):
            return handler.hint(self)
        if self.boss.active:
            return self.boss.hint()
        if not self.can_time_travel():
            return "A/D move | L: toggle flashlight" if self.flashlight else "A/D move"
        if self.chamber_number >= 2 or self.time_unlocked:
            return self.puzzles.hint() + (" | L: light" if self.flashlight else "")
        return "A/D move | SPACE jump | Explore the chamber"
