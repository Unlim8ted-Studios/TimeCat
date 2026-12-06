"""Compile the source sheet's text-on-path to the existing pixel lettering glyphs."""
import math
from engine.render import FONT
from engine.render.vector import flatten_path
from tools.artwork.svg_paths import path_commands


def text_polygons(element, root):
    props=dict(pair.split(":",1) for pair in element.get("style","").split(";") if ":" in pair)
    size=float(element.get("font-size",props.get("font-size",16)))
    text="".join(element.itertext()).strip().upper()
    child=next((node for node in element if node.tag.endswith("}textPath")),None)
    path=None
    if child is not None:
        href=child.get("href",child.get("{http://www.w3.org/1999/xlink}href",""))
        path=next((node for node in root.iter() if node.get("id")==href.lstrip("#")),None)
    points=[]
    if path is not None:
        contours=flatten_path(tuple(path_commands(path.get("d",""))),.05)
        points=list(contours[0]) if contours else []
    advance=size*.7
    if child is not None and child.get("textLength"):
        advance=float(child.get("textLength"))/max(1,len(text))
    lengths=[0]
    for a,b in zip(points,points[1:]):lengths.append(lengths[-1]+math.dist(a,b))
    def position(distance):
        if len(points)<2:return float(element.get("x",0))+distance,float(element.get("y",0)),0
        index=next((i for i in range(len(points)-1) if lengths[i+1]>=distance),len(points)-2)
        a,b=points[index],points[index+1];t=(distance-lengths[index])/max(1e-9,lengths[index+1]-lengths[index])
        return a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t,math.atan2(b[1]-a[1],b[0]-a[0])
    result=[]
    for index,character in enumerate(text):
        x,y,angle=position(index*advance);c,s=math.cos(angle),math.sin(angle)
        for bit,value in enumerate(FONT.get(character,"0"*15)):
            if value!="1":continue
            dx,dy=(bit%3)*advance/4,(bit//3-5)*size/5
            box=[(dx,dy),(dx+advance/4,dy),(dx+advance/4,dy+size/5),(dx,dy+size/5)]
            result.append([(x+px*c-py*s,y+px*s+py*c) for px,py in box])
    return result
