"""Small destination clearance corrections and local blocked-travel previews."""
import math
from engine.collisions import overlap_depth,support_height
from engine.helpers import overlaps as rectangle_overlaps

def overlaps(body,solid):
    if getattr(solid,"polygon_points",None):return solid.body_overlap(body.x,body.y,body.width,body.height,0)>1e-7
    return rectangle_overlaps(body,solid)

MAX_CORRECTION=.5
MAX_FLOOR_CORRECTION=1.

def destination_clearance(game,colliders,carried=None):
    player=game.player;x,y=player.x,player.y
    candidates={(0.,0.)}
    for solid in colliders:
        if not overlaps(player,solid):continue
        for dx,dy in ((solid.x-player.width-x-.001,0),(solid.x+solid.width-x+.001,0),
                      (0,solid.y-player.height-y-.001),(0,solid.y+solid.height-y+.001)):
            if math.hypot(dx,dy)<=MAX_CORRECTION:candidates.add((dx,dy))
    # Walking collision deliberately tolerates some overlap below the feet;
    # time travel must instead place the cat fully above the new surface.
    # Allow a one-grid-unit floor adjustment without enlarging wall nudges.
    if hasattr(game,'surface'):
        floor=support_height(game,x,player.width,y+MAX_FLOOR_CORRECTION)
        if floor is not None and 0<floor-y<=MAX_FLOOR_CORRECTION:
            candidates.add((0.,floor-y+.001))
    # Also handle irregular terrain edges, using a bounded local search.
    for step in range(1,11):
        distance=step*.05
        for dx,dy in ((distance,0),(-distance,0),(0,distance),(0,-distance)):
            candidates.add((dx,dy))
    xs={dx for dx,dy in candidates};ys={dy for dx,dy in candidates}
    candidates.update((dx,dy) for dx in xs for dy in ys if math.hypot(dx,dy)<=MAX_CORRECTION)
    for dx,dy in sorted(candidates,key=lambda pair:(math.hypot(*pair),abs(pair[1]),pair[0],pair[1])):
        player.x,player.y=x+dx,y+dy
        if any(overlaps(player,solid) for solid in colliders):continue
        if overlap_depth(game,player.x,player.y,player.width,player.height,0)>.01:continue
        if carried is not None and overlap_depth(game,carried.x+dx,carried.y+dy,carried.width,carried.height,0)>.01:continue
        return dx,dy
    player.x,player.y=x,y
    return None

def show_blocked_destination(game,colliders,target):
    player=game.player;cx=player.x+player.width/2;cy=player.y+player.height/2
    outlines=[(s.x,s.y,s.width,s.height) for s in colliders if s.x<cx+15 and s.x+s.width>cx-15 and s.y<cy+15 and s.y+s.height>cy-15]
    game.timeline_ghost=(game.elapsed_time,cx,cy,outlines,target)

def draw_destination_ghost(game,canvas):
    ghost=getattr(game,'timeline_ghost',None)
    if ghost is None:return
    start,cx,cy,outlines,target=ghost;progress=(game.elapsed_time-start)/.85
    if progress>=1:game.timeline_ghost=None;return
    alpha=math.sin(max(0,progress)*math.pi)*.75
    color=(156,223,240) if target=='lab' else (143,203,155)
    for x,y,w,h in outlines:
        left=max(x,cx-15);right=min(x+w,cx+15);bottom=max(y,cy-15);top=min(y+h,cy+15)
        if left>right or bottom>top:continue
        if cx-15<=x<=cx+15:canvas.line(x,bottom,x,top,color,alpha)
        if cx-15<=x+w<=cx+15:canvas.line(x+w,bottom,x+w,top,color,alpha)
        if cy-15<=y<=cy+15:canvas.line(left,y,right,y,color,alpha)
        if cy-15<=y+h<=cy+15:canvas.line(left,y+h,right,y+h,color,alpha)
