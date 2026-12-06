"""World-space targets for the cat's existing hip/knee/paw limb chains."""
import math
from engine.helpers import clamp
from engine.render import FONT


def solve_limb(hip, target, upper=1.7, lower=1.7, bend=1):
    dx, dy = target[0] - hip[0], target[1] - hip[1]
    distance = max(.001, math.hypot(dx, dy))
    reach = min(distance, upper + lower - .001)
    ux, uy = dx / distance, dy / distance
    along = (upper * upper - lower * lower + reach * reach) / (2 * reach)
    height = math.sqrt(max(0, upper * upper - along * along))
    knee = (hip[0] + ux * along - uy * height * bend,
            hip[1] + uy * along + ux * height * bend)
    return knee, (hip[0] + ux * reach, hip[1] + uy * reach)


def verlet_chain(nodes, previous, anchor, count, length, damping, iterations,
                 dt, initialize, force, surface, reset_distance=12, clearance=.5):
    """Advance a pinned rope; authored graphs supply its shape and forces."""
    count=int(count);iterations=int(iterations)
    if not 2<=count<=1024 or not 1<=iterations<=128:
        raise ValueError('Invalid chain resolution')
    if length<=0 or dt<0:raise ValueError('Chain length and time must be positive')
    if nodes is None or len(nodes)!=count or math.dist(nodes[0],anchor)>reset_distance:
        nodes=[list(initialize(index)) for index in range(count)]
        previous=[point[:] for point in nodes]
    for index in range(1,count):
        node=nodes[index];old=node[:];fx,fy=force(index)
        node[0]+=(node[0]-previous[index][0])*damping+fx*dt*dt
        node[1]+=(node[1]-previous[index][1])*damping+fy*dt*dt
        previous[index]=old
    for _ in range(iterations):
        nodes[0]=list(anchor)
        for index in range(1,count):
            parent,node=nodes[index-1],nodes[index]
            dx,dy=node[0]-parent[0],node[1]-parent[1]
            distance=max(.001,math.hypot(dx,dy));error=(distance-length)/distance
            if index>1:
                parent[0]+=dx*error*.5;parent[1]+=dy*error*.5
            node[0]-=dx*error*(1 if index==1 else .5)
            node[1]-=dy*error*(1 if index==1 else .5)
            floor=surface(node[0])
            if floor is not None:node[1]=max(node[1],floor+clearance)
    return {'nodes':nodes,'previous':previous}


WARNING_TEXT = "DON'T TRUST HIM. KEEP IT ALIVE."


def blood_strokes(x, y, scale=.3):
    return text_strokes(WARNING_TEXT,x,y,scale)


def text_strokes(text,x,y,scale=.3):
    strokes = []
    for index, character in enumerate(text):
        glyph = FONT.get(character, "0" * 15)
        for bit, value in enumerate(glyph):
            if value == "1":
                px = x + (index * 4 + bit % 3) * scale
                py = y + (4 - bit // 3) * scale
                strokes.append(((px, py), (px + scale * .85, py)))
    return strokes


def writing_target(strokes, progress):
    cursor = clamp(progress, 0, .999999) * len(strokes)
    index = int(cursor)
    start, end = strokes[index]
    t = cursor - index
    return start[0] + (end[0] - start[0]) * t, start[1] + (end[1] - start[1]) * t
