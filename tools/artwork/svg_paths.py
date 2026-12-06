"""Parse SVG paths without expanding curves to lists of line segments."""
import math
import re
from tools.artwork.svg_shapes import NUM


def arc_cubics(start, values):
    rx, ry, degrees, large, sweep, ex, ey = values
    end = (ex, ey)
    rx, ry = abs(rx), abs(ry)
    if not rx or not ry or start == end: return [("L", *end)]
    phi = math.radians(degrees)
    c,s = math.cos(phi), math.sin(phi)
    dx,dy = (start[0]-ex)/2,(start[1]-ey)/2
    xp,yp = c*dx+s*dy,-s*dx+c*dy
    scale = max(1, math.hypot(xp/rx, yp/ry))
    rx,ry = rx*scale,ry*scale
    factor = math.sqrt(max(0,(rx*rx*ry*ry-rx*rx*yp*yp-ry*ry*xp*xp)/max(1e-30,rx*rx*yp*yp+ry*ry*xp*xp))) * (-1 if bool(large)==bool(sweep) else 1)
    cxp,cyp = factor*rx*yp/ry,-factor*ry*xp/rx
    cx,cy = c*cxp-s*cyp+(start[0]+ex)/2,s*cxp+c*cyp+(start[1]+ey)/2
    first = math.atan2((yp-cyp)/ry,(xp-cxp)/rx)
    last = math.atan2((-yp-cyp)/ry,(-xp-cxp)/rx)
    delta = (last-first) % math.tau
    if not sweep:delta -= math.tau
    count = max(1,math.ceil(abs(delta)/(math.pi/2)))
    result=[]
    def point(a):return (cx+c*rx*math.cos(a)-s*ry*math.sin(a),cy+s*rx*math.cos(a)+c*ry*math.sin(a))
    def derivative(a):return (-c*rx*math.sin(a)-s*ry*math.cos(a),-s*rx*math.sin(a)+c*ry*math.cos(a))
    for i in range(count):
        a,b = first+delta*i/count,first+delta*(i+1)/count
        k=4/3*math.tan((b-a)/4)
        p,q=point(a),point(b);u,v=derivative(a),derivative(b)
        result.append(("C",p[0]+k*u[0],p[1]+k*u[1],q[0]-k*v[0],q[1]-k*v[1],*q))
    result[-1]=(*result[-1][:-2],*end)
    return result


def path_commands(data):
    tokens=re.findall(r"[MmLlHhVvCcSsQqTtAaZz]|"+NUM,data)
    arity={"M":2,"L":2,"H":1,"V":1,"C":6,"S":4,"Q":4,"T":2,"A":7}
    index=0;command=None;point=(0,0);start=point;control=None;previous=None;out=[]
    while index<len(tokens):
        if tokens[index].isalpha():command=tokens[index];index+=1
        if command is None:raise ValueError("Malformed SVG path")
        kind=command.upper();relative=command.islower()
        if kind=="Z":
            out.append(("Z",));point=start;control=None;previous="Z";command=None;continue
        count=arity[kind]
        values=list(map(float,tokens[index:index+count]));index+=count
        if len(values)!=count:raise ValueError("Incomplete SVG path")
        def coord(x,y):return (x+point[0],y+point[1]) if relative else (x,y)
        if kind in ("M","L"):
            point=coord(*values);out.append((kind,*point))
            if kind=="M":start=point;command="l" if relative else "L"
        elif kind=="H":point=(point[0]+values[0] if relative else values[0],point[1]);out.append(("L",*point))
        elif kind=="V":point=(point[0],point[1]+values[0] if relative else values[0]);out.append(("L",*point))
        elif kind=="C":
            a,b,end=coord(*values[:2]),coord(*values[2:4]),coord(*values[4:]);out.append(("C",*a,*b,*end));point=end;control=b
        elif kind=="S":
            a=(2*point[0]-control[0],2*point[1]-control[1]) if previous in ("C","S") else point
            b,end=coord(*values[:2]),coord(*values[2:]);out.append(("C",*a,*b,*end));point=end;control=b
        elif kind=="Q":
            a,end=coord(*values[:2]),coord(*values[2:]);out.append(("Q",*a,*end));point=end;control=a
        elif kind=="T":
            a=(2*point[0]-control[0],2*point[1]-control[1]) if previous in ("Q","T") else point
            end=coord(*values);out.append(("Q",*a,*end));point=end;control=a
        elif kind=="A":
            end=coord(*values[-2:]);out.extend(arc_cubics(point,(*values[:-2],*end)));point=end
        if kind not in ("C","S","Q","T"):control=None
        previous=kind
    return out
