import math


def clamp(value, minimum, maximum):
    return max(minimum, min(maximum, value))


def mix(start_color, end_color, amount):
    return tuple(
        (
            int(start_channel + (end_channel - start_channel) * amount)
            for start_channel, end_channel in zip(start_color, end_color)
        )
    )


PAST = "lab"
PRESENT = "moss"
BOTH = (PAST, PRESENT)


def overlaps(first, second):
    if getattr(second,'polygon_points',None):return second.body_overlap(first.x,first.y,first.width,first.height,0)>1e-7
    if getattr(first,'polygon_points',None):return first.body_overlap(second.x,second.y,second.width,second.height,0)>1e-7
    return (
        first.x < second.x + second.width
        and first.x + first.width > second.x
        and first.y < second.y + second.height
        and first.y + first.height > second.y
    )


def tunnel_profile(distance, width, height=8, seed=17, roughness=1):
    fade = max(0, min(1, distance / 8, (width - distance) / 8))
    floor = (
        (
            math.sin((distance + seed) / 7) * 0.85
            + math.sin((distance + seed * 2) / 2.4) * 0.2
        )
        * roughness
        * fade
    )
    ceiling = (
        height
        + (
            math.sin((distance + seed) / 4.1) * 0.8
            + math.sin((distance + seed * 3) / 1.7) * 0.3
        )
        * roughness
        * fade
    )
    return floor, max(floor + 7, ceiling)


def build_burrow(world, data):
    from engine.entities import Entity

    x, y, width, height = data["x"], data["y"], data["width"], data["height"]
    parent = world.game.add(Entity(x, y, width, height, 2))
    fill=bool(data.get('fill_polygon') and data.get('dirt_polygon'))
    if fill:
        polygon=data['dirt_polygon'];left=min(p[0] for p in polygon);right=max(p[0] for p in polygon)
        low=min(p[1] for p in polygon);high=max(p[1] for p in polygon)
        step=max(2,(right-left)/512)
        edges=sorted({left,right,*[left+i*step for i in range(1,math.ceil((right-left)/step))],*[v for v in (x,x+width) if left<v<right]})
        slices=[(a,b-a) for a,b in zip(edges,edges[1:])]
    else:slices=[(x+d,min(2,width-d)) for d in range(0,math.ceil(width),2)]
    for start,step in slices:
        distance=max(0,min(width,start-x))
        floor,ceiling=tunnel_profile(distance,width,height,data.get('seed',17),data.get('roughness',1))
        spans=((low,high),) if fill and (start+step<=x or start>=x+width) else ((low if fill else y-12,y+floor),(y+ceiling,high if fill else y+height+48))
        for bottom,top in spans:
            if top<=bottom:continue
            polygon=None
            if data.get('dirt_polygon'):
                from engine.polygon_solids import clip,area
                polygon=clip(data['dirt_polygon'],(start,bottom,step,top-bottom))
                if len(polygon)<3 or area(polygon)<.001:continue
            block=world.block(start,bottom,step,top-bottom,data.get('timelines',('moss',)))
            if polygon:
                from engine.polygon_solids import attach
                attach(block,polygon)
            block.material='dirt';block.tunnel_dirt=True;block.editor_id=data['id']
    return parent


def section_bounds(data):
    """World-space vertical bounds for a movable authored level section."""
    bottom, top = data["floor"] - 12, data["floor"] + 36
    for item in data["objects"]:
        y = item["y"]
        height = item.get("height", 17 if item["type"] in ("rat", "decoration") else 8)
        bottom = min(bottom, y)
        top = max(top, y + height)
        if item["type"] == "piston":
            bottom = min(bottom, item["floor"] - 20)
    return data["left"], bottom, data["right"], top


def follow_camera(game, camera, delta_time, zoom=1.0, height=0.35):
    camera.zoom += (zoom - camera.zoom) * min(1, delta_time * 4)
    if abs(camera.zoom - zoom) < 0.001:
        camera.zoom = zoom
    camera.x += (game.player.x - camera.visible_width * 0.36 - camera.x) * min(1, delta_time * 5)
    camera.y += (game.player.y - camera.visible_height * height - camera.y) * min(1, delta_time * 5)
    camera.shake_time = max(0, camera.shake_time - delta_time)
