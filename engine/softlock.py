"""Conservative, bounded softlock checks independent of the mechanics module."""
import math
import time
from engine.helpers import BOTH, PAST, PRESENT
from engine.collisions import overlap_depth
from engine.entities import Box,Door,Piston,SwingingPlatform

class SoftlockWatch:
    """Recover only clear physical traps or irretrievable puzzle objects.

    Being idle, choosing the wrong timeline or pausing to solve a puzzle is safe.
    This deliberately avoids guessing the solution to an arbitrary chamber.
    """

    def __init__(self):
        self.enabled=True
        self.sample_time = 0
        self.blocked_time = 0
        self.last_position = None
        self.context = None
        self.reason = ""
        self.resource_shortage=False

    def enclosed_pocket(self, game):
        """Prove enclosure in both dates, allowing reachable switches to open doors.

        This is a conservative free-flight search: boxes and jump limits cannot
        make a solvable room look trapped. Obstacle edges and interval midpoints
        replace the old fixed-radius grid, so a large sealed room is still found.
        """

        self.resource_shortage=False
        from bisect import bisect_left, bisect_right
        from collections import deque
        from engine.entities import Box,Door,Piston,SwingingPlatform
        scene,player=game.dungeon,game.player
        deadline=time.perf_counter()+.012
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
        from engine.puzzle_feasibility import CircuitModel
        model=CircuitModel(scene)
        for phase in phases:
            for solid in game.solids:
                if solid.dead or isinstance(solid,(Box,Piston,SwingingPlatform)):continue
                from engine.level_regions import resident
                if not resident(game,solid):continue
                if phase not in getattr(solid,"timelines",(scene.timeline,)):continue
                if solid.x+solid.width<left or solid.x-player.width>right or solid.y+solid.height<bottom or solid.y-player.height>top:continue
                if isinstance(solid,Door):
                    if solid.normally_open or solid.latched.get(phase,False):continue
                    # Script and graph gates may open through actions outside
                    # the pressure-plate model; they cannot prove enclosure.
                    graph_open=getattr(solid,'_graph_open',None)
                    needs_resources=model.persistent_requirements(solid)
                    known_graph=(getattr(solid,'editor_id',None),'open') in model.links and model.condition(solid) is not None
                    if graph_open is True and not needs_resources:continue
                    if graph_open is False and not (*solid.inputs,*solid.latch_inputs) and not known_graph:continue
                    if phase==scene.timeline and (solid.powered or not solid.enabled) and not needs_resources:continue
                    if phase==scene.timeline and not solid.enabled and not solid.powered:continue
                elif phase==scene.timeline and not solid.enabled:continue
                barriers[phase].append(solid)
                xs.update((max(left,solid.x-player.width+.02),min(right,solid.x+solid.width-.02)))
                ys.update((max(bottom,solid.y-player.height+.02),min(top,solid.y+solid.height-.02)))
        for plate in plates:
            if left<=plate.x<=right and bottom<=plate.y<=top:
                xs.update((max(left,plate.x+.5-player.width),min(right,plate.x+plate.width-.5)))
                ys.add(plate.y)
        for box in scene.puzzles.boxes:
            if box.dead:continue
            positions=[(box.x,box.y)]+list(getattr(box,'positions',{}).values())
            for bx,by in positions:
                if left<=bx<=right and bottom<=by<=top:xs.add(bx);ys.add(by)
        def axis(values):
            values=sorted(values)
            return sorted(set(values)|{(a+b)/2 for a,b in zip(values,values[1:])})
        xs,ys=axis(xs),axis(ys);width=len(xs);height=len(ys)
        if width*height*len(phases)>16000:return False
        start=(xs.index(player.x),ys.index(player.y),scene.timeline)
        opened={phase:set() for phase in phases}
        while True:
            if time.perf_counter()>deadline:return False
            occupied={}
            for phase in phases:
                cells=set()
                for solid in barriers[phase]:
                    if solid in opened[phase]:continue
                    x0=bisect_right(xs,solid.x-player.width+.02);x1=bisect_left(xs,solid.x+solid.width-.02)
                    y0=bisect_right(ys,solid.y-player.height+.02);y1=bisect_left(ys,solid.y+solid.height-.02)
                    for y in range(y0,y1):
                        if getattr(solid,'polygon_points',None):
                            for x in range(x0,x1):
                                if solid.body_overlap(xs[x],ys[y],player.width,player.height,0)>.01:cells.add(y*width+x)
                        else:cells.update(range(y*width+x0,y*width+x1))
                occupied[phase]=cells
            queue=deque([start]);seen={start}
            while queue:
                if len(seen)%128==0 and time.perf_counter()>deadline:return False
                x,y,phase=queue.popleft()
                if x in (0,width-1) or y in (0,height-1):return False
                candidates=[(x+1,y,phase),(x-1,y,phase),(x,y+1,phase),(x,y-1,phase)]
                if travel:candidates.append((x,y,PRESENT if phase==PAST else PAST))
                for point in candidates:
                    if point not in seen and point[1]*width+point[0] not in occupied[point[2]]:
                        seen.add(point);queue.append(point)
            reachable={phase:set() for phase in phases}
            for plate in plates:
                for phase in phases:
                    if phase not in getattr(plate,"timelines",BOTH):continue
                    x0=bisect_right(xs,plate.x+.5-player.width);x1=bisect_left(xs,plate.x+plate.width-.5)
                    y0=bisect_left(ys,plate.y-1);y1=bisect_right(ys,plate.y+1)
                    if any((x,y,phase) in seen for y in range(y0,y1) for x in range(x0,x1)):
                        reachable[phase].add(plate.name)
            resources={phase:[] for phase in phases}
            for phase in phases:
                for box in scene.puzzles.boxes:
                    if box.dead:continue
                    if box.timebox and box.timeline!=phase:
                        if not travel:continue
                        bx,by=box.x,box.y
                    elif phase==scene.timeline or box.timebox:bx,by=box.x,box.y
                    else:bx,by=box.positions.get(phase,box.initial_state[:2])
                    x0=bisect_left(xs,bx-player.width-2);x1=bisect_right(xs,bx+box.width+2)
                    y0=bisect_left(ys,by-3);y1=bisect_right(ys,by+box.height+3)
                    movable=not getattr(box,'trapped',False) and any((ix,iy,era) in seen for era in (phases if box.timebox and travel else (phase,)) for iy in range(y0,y1) for ix in range(x0,x1))
                    if movable or (not box.timebox or box.timeline==phase):resources[phase].append((box,bx,by,movable))
            expanded=False
            for phase in phases:
                for solid in barriers[phase]:
                    if not isinstance(solid,Door) or solid in opened[phase]:continue
                    if model.can_open(game,solid,phase,reachable[phase],resources[phase],deadline):
                        opened[phase].add(solid);expanded=True
                    elif model.persistent_requirements(solid):self.resource_shortage=True
            if not expanded:return True

    def update(self, game, delta_time):
        if not self.enabled:return
        self.sample_time += delta_time
        if self.sample_time < 0.25:
            return
        elapsed, self.sample_time = self.sample_time, 0
        scene = game.dungeon
        if scene is None or game.controls_locked or getattr(scene,'completed',False) or getattr(getattr(scene,'boss',None),'active',False) or getattr(getattr(scene,'finale',None),'intentional_trap',False) or (scene.active_data['id'] in ('dungeon_intro','loop_dungeon_intro') and not getattr(scene,'rat_spoken',False)):
            self.blocked_time = 0
            return
        from engine.entities import Box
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
        if not all(math.isfinite(value) for value in position):
            self.reason='Invalid player position';game.recovery_detail=self.reason
            scene.respawn(game,'softlock');return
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
        from engine.collisions import horizontal_limit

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
                self.reason = "Not enough reachable boxes to hold the exit switches" if self.resource_shortage else "Trapped between closed barriers"
        self.blocked_time = self.blocked_time + elapsed if trapped else 0
        if self.blocked_time > 3:
            self.blocked_time = 0
            game.recovery_detail=self.reason or "No physical way forward"
            scene.respawn(game, "softlock")
