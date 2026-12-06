"""Compact vector drawing commands shared by every canvas backend."""
import math
from functools import lru_cache


def _flatness(points):
    start, end = points[0], points[-1]
    dx, dy = end[0] - start[0], end[1] - start[1]
    length = math.hypot(dx, dy)
    if length < 1e-12:
        return max(math.dist(start, point) for point in points[1:])
    return max(abs(dx * (start[1] - p[1]) - (start[0] - p[0]) * dy) / length for p in points[1:-1])


def bezier_points(points, tolerance=0.05, depth=0):
    if depth >= 12 or _flatness(points) <= tolerance:
        return [points[0], points[-1]]
    levels = [points]
    while len(levels[-1]) > 1:
        levels.append(tuple(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) for a, b in zip(levels[-1], levels[-1][1:])))
    left = tuple(level[0] for level in levels)
    right = tuple(level[-1] for level in reversed(levels))
    return bezier_points(left, tolerance, depth + 1)[:-1] + bezier_points(right, tolerance, depth + 1)


@lru_cache(maxsize=1024)
def flatten_path(commands, tolerance):
    contours, points, cursor, start = [], [], (0, 0), (0, 0)
    for command in commands:
        kind, values = command[0], command[1:]
        if kind == "M":
            if points: contours.append(tuple(points))
            cursor = start = tuple(values)
            points = [cursor]
        elif kind == "L":
            cursor = tuple(values)
            points.append(cursor)
        elif kind in ("C", "Q"):
            controls = tuple(zip(values[::2], values[1::2]))
            points.extend(bezier_points((cursor,) + controls, tolerance)[1:])
            cursor = controls[-1]
        elif kind == "Z":
            if points and points[-1] != start: points.append(start)
            cursor = start
    if points: contours.append(tuple(points))
    return tuple(contours)


class VectorCommands:
    def local(self, x, y, width, height):
        """Use normalized artwork coordinates without repeating affine expressions."""
        return LocalCanvas(self, x, y, width, height)

    def curve(self, points, color, alpha=1, stroke_width=1):
        """Draw one quadratic (3 points) or cubic (4 points) Bezier curve."""
        if len(points) not in (3, 4): raise ValueError("A curve needs 3 or 4 control points.")
        kind = "Q" if len(points) == 3 else "C"
        self.path((("M", *points[0]), (kind, *(v for p in points[1:] for v in p))), color, alpha, fill=False, stroke_width=stroke_width)

    def ellipse(self, x, y, radius_x, radius_y, color, alpha=1, fill=True, stroke_width=1, axis_x=None, axis_y=None, gradient=None, stroke=None, stroke_alpha=1):
        """Draw an ellipse, optionally using affine axis vectors for SVG transforms."""
        u, v = axis_x or (radius_x, 0), axis_y or (0, radius_y)
        k = 0.5522847498307936
        def p(a, b): return (x + u[0] * a + v[0] * b, y + u[1] * a + v[1] * b)
        commands = [("M", *p(1, 0))]
        for a,b,c in [((1,k),(k,1),(0,1)),((-k,1),(-1,k),(-1,0)),((-1,-k),(-k,-1),(0,-1)),((k,-1),(1,-k),(1,0))]:
            commands.append(("C", *p(*a), *p(*b), *p(*c)))
        commands.append(("Z",))
        self.path(commands, color, alpha, fill, stroke_width, gradient=gradient, stroke=stroke, stroke_alpha=stroke_alpha)

    def compound_polygon(self, contours, color, alpha=1, fill_rule="nonzero"):
        contours = [points for points in contours if len(points) >= 3]
        if len(contours) == 1:
            self.polygon(contours[0], color, alpha)
            return
        if not contours:return
        if not hasattr(self, "screen_position"):
            for points in contours:self.polygon(points,color,alpha)
            return
        projected = [[self.screen_position(x,y) for x,y in points] for points in contours]
        lower=max(0,math.floor(min(y for points in projected for x,y in points)))
        upper=min(self.height,math.ceil(max(y for points in projected for x,y in points)))
        for row in range(lower,upper):
            scan=row+0.5;crossings=[]
            for points in projected:
                for a,b in zip(points,points[1:]+points[:1]):
                    if min(a[1],b[1]) <= scan < max(a[1],b[1]):
                        crossings.append((a[0]+(scan-a[1])*(b[0]-a[0])/(b[1]-a[1]),1 if b[1]>a[1] else -1))
            crossings.sort();winding=0;start=None
            for x,direction in crossings:
                was = bool(winding % 2) if fill_rule=="evenodd" else winding!=0
                winding+=direction
                inside = bool(winding % 2) if fill_rule=="evenodd" else winding!=0
                if inside and not was:start=x
                elif was and not inside and start is not None:
                    left=max(0,math.ceil(start-0.5));right=min(self.width,math.ceil(x-0.5))
                    if right>left:
                        wx,wy=self.world_position(left,row)
                        self.rectangle(wx,wy,(right-left)*self.world_units_per_pixel,self.world_units_per_pixel,color,alpha)

    def path(self, commands, color, alpha=1, fill=True, stroke_width=1, fill_rule="nonzero", gradient=None, stroke=None, stroke_alpha=1):
        """Draw connected M/L/Q/C/Z commands; cache tessellation across camera moves."""
        unit = getattr(self, "world_units_per_pixel", 0.1)
        tolerance = max(0.00001, float(unit) * 0.3)
        contours = flatten_path(tuple(tuple(c) for c in commands), round(tolerance, 7))
        if fill and gradient:
            stops=tuple((t,tuple(rgb)) for t,rgb in gradient["stops"])
            for points,paint in gradient_polygons(contours,stops,tuple(gradient["axis"]),tuple(gradient.get("radial",()))):
                getattr(self, "gradient_polygon", self.polygon)(points,paint,alpha)
        elif fill:
            if hasattr(self, "compound_polygon"):
                self.compound_polygon(contours, color, alpha, fill_rule)
            else:
                for points in contours: self.polygon(points, color, alpha)
        else:
            for points in contours:
                if hasattr(self, "stroke_path"):
                    self.stroke_path(points, color, alpha, stroke_width)
                    continue
                if stroke_width <= unit and hasattr(self, "polyline"):
                    self.polyline(points, color, alpha)
                else:
                    for a,b in zip(points, points[1:]):
                        if stroke_width <= unit:
                            self.line(*a, *b, color, alpha)
                        else:
                            dx,dy = b[0]-a[0],b[1]-a[1]
                            length = math.hypot(dx,dy)
                            if not length:continue
                            nx,ny = -dy/length*stroke_width/2,dx/length*stroke_width/2
                            self.polygon([(a[0]+nx,a[1]+ny),(b[0]+nx,b[1]+ny),(b[0]-nx,b[1]-ny),(a[0]-nx,a[1]-ny)],color,alpha)
        if stroke is not None:
            self.path(commands, stroke, stroke_alpha, fill=False, stroke_width=stroke_width)


@lru_cache(maxsize=512)
def gradient_polygons(contours, stops, axis, radial):
    points=[p for contour in contours for p in contour]
    if not points:return ()
    left,right=min(x for x,y in points),max(x for x,y in points)
    bottom,top=min(y for x,y in points),max(y for x,y in points)
    def paint(t):
        a,b=stops[0],stops[-1]
        for first,last in zip(stops,stops[1:]):
            if first[0]<=t<=last[0]:a,b=first,last;break
        ratio=max(0,min(1,(t-a[0])/max(1e-9,b[0]-a[0])))
        return tuple(round(x+(y-x)*ratio) for x,y in zip(a[1],b[1]))
    def clip(polygon, distance):
        if not polygon:return []
        out=[];previous=polygon[-1];old=distance(previous)
        for point in polygon:
            current=distance(point)
            if (current>=0)!=(old>=0):
                t=old/(old-current)
                out.append((previous[0]+(point[0]-previous[0])*t,previous[1]+(point[1]-previous[1])*t))
            if current>=0:out.append(point)
            previous,old=point,current
        return out
    out=[]
    if radial:
        cx,cy,r=radial;cx,cy=left+cx*(right-left),top-cy*(top-bottom)
        rx,ry=(right-left)*r,(top-bottom)*r
        for contour in contours:out.append((tuple(contour),stops[-1][1]))
        for band in range(16,0,-1):
            fraction=band/16
            circle=[(cx+math.cos(i*math.tau/32)*rx*fraction,cy+math.sin(i*math.tau/32)*ry*fraction) for i in range(32)]
            for contour in contours:
                polygon=list(contour)
                for a,b in zip(circle,circle[1:]+circle[:1]):
                    polygon=clip(polygon,lambda p,a=a,b=b:(b[0]-a[0])*(p[1]-a[1])-(b[1]-a[1])*(p[0]-a[0]))
                if len(polygon)>=3:out.append((tuple(polygon),paint((band-.5)/16)))
    else:
        x1,y1,x2,y2=axis
        origin=(left+x1*(right-left),top-y1*(top-bottom))
        vx,vy=(x2-x1)*(right-left),-(y2-y1)*(top-bottom)
        length=max(1e-12,vx*vx+vy*vy)
        def project(p):return ((p[0]-origin[0])*vx+(p[1]-origin[1])*vy)/length
        for band in range(16):
            low,high=band/16,(band+1)/16
            for contour in contours:
                polygon=clip(contour,lambda p:project(p)-low) if band else list(contour)
                if band<15:polygon=clip(polygon,lambda p:high-project(p))
                if len(polygon)>=3:out.append((tuple(polygon),paint((band+.5)/16)))
    return tuple(out)


class TranslatedCanvas(VectorCommands):
    """Offset world artwork while retaining the viewport's size and scale."""
    def __init__(self,canvas,dx,dy):
        self.canvas=canvas;self.dx=dx;self.dy=dy
        self.adapter=canvas.local(dx,dy,1,1)
        self.x=canvas.x-dx;self.y=canvas.y-dy

    def __getattr__(self,name):
        if name in ('pixel','line','rectangle','polygon','path','ellipse','circle','screen_position','screen_pixel'):
            return getattr(self.adapter,name)
        return getattr(self.canvas,name)

    def world_position(self,x,y):
        px,py=self.canvas.world_position(x,y)
        return px-self.dx,py-self.dy

    def pixel(self,*args,**kwargs):return self.adapter.pixel(*args,**kwargs)
    def line(self,*args,**kwargs):return self.adapter.line(*args,**kwargs)
    def rectangle(self,*args,**kwargs):return self.adapter.rectangle(*args,**kwargs)
    def polygon(self,*args,**kwargs):return self.adapter.polygon(*args,**kwargs)
    def path(self,*args,**kwargs):return self.adapter.path(*args,**kwargs)
    def ellipse(self,*args,**kwargs):return self.adapter.ellipse(*args,**kwargs)
    def circle(self,*args,**kwargs):return self.adapter.circle(*args,**kwargs)
    def screen_position(self,*args):return self.adapter.screen_position(*args)


class LocalCanvas(VectorCommands):
    """Affine adapter for compact, editable per-entity drawing commands."""
    def __init__(self, canvas, x, y, width, height):
        self.canvas, self.x, self.y = canvas, x, y
        self.width, self.height = width, height
        unit=getattr(canvas,'world_units_per_pixel',.1)
        self.world_units_per_pixel=unit/width if width else unit

    def screen_position(self,x,y):
        return self.canvas.screen_position(*self.point(x,y))

    def screen_pixel(self,*args):
        self.canvas.screen_pixel(*args)

    def circle(self,x,y,radius,color,alpha=1):
        self.ellipse(x,y,radius,radius,color,alpha)

    def pixel(self,x,y,color,alpha=1):
        self.canvas.pixel(*self.point(x,y),color,alpha)

    def point(self, x, y):
        return self.x + x * self.width, self.y + y * self.height

    def rectangle(self, x, y, width, height, color, alpha=1):
        self.canvas.rectangle(*self.point(x, y), width * self.width, height * self.height, color, alpha)

    def line(self, x, y, end_x, end_y, color, alpha=1):
        self.canvas.line(*self.point(x,y), *self.point(end_x,end_y), color, alpha)

    def polygon(self, points, color, alpha=1):
        self.canvas.polygon([self.point(x,y) for x,y in points], color, alpha)

    def path(self, commands, color, alpha=1, fill=True, stroke_width=1, **options):
        transformed = [(c[0], *(v for i in range(1,len(c),2) for v in self.point(c[i],c[i+1]))) for c in commands]
        self.canvas.path(transformed, color, alpha, fill, stroke_width * math.sqrt(abs(self.width*self.height)), **options)

    def ellipse(self, x, y, radius_x, radius_y, color, alpha=1, fill=True, stroke_width=1, axis_x=None, axis_y=None, **options):
        u,v = axis_x or (radius_x,0), axis_y or (0,radius_y)
        self.canvas.ellipse(*self.point(x,y), 0, 0, color, alpha, fill, stroke_width * math.sqrt(abs(self.width*self.height)), axis_x=(u[0]*self.width,u[1]*self.height), axis_y=(v[0]*self.width,v[1]*self.height), **options)
