"""Capture an object's current drawing and compile edited primitives back to Python."""

import copy
import math
import uuid
from engine.render.vector import VectorCommands


class ArtCapture(VectorCommands):
    def __init__(self, x, y, width, height):
        self.x, self.y = x, y
        self.world_width, self.world_height = width, height
        self.width, self.height = 200, 200
        self.world_units_per_pixel = min(width, height) / 200
        self.shapes = []

    def point(self, x, y):
        return [(x-self.x)/self.world_width, 1-(y-self.y)/self.world_height]

    def add(self, shape):
        if len(self.shapes) >= 5000:
            raise ValueError("This drawing is too detailed to capture. Use terrain editing for ground.")
        self.shapes.append(shape)

    def polygon(self, points, color, alpha=1):
        self.add(dict(kind="polygon", points=[self.point(x,y) for x,y in points], color=list(color), opacity=alpha))

    def rectangle(self, x, y, width, height, color, alpha=1):
        self.polygon([(x,y),(x+width,y),(x+width,y+height),(x,y+height)], color, alpha)

    def line(self, x, y, end_x, end_y, color, alpha=1):
        self.add(dict(kind="line", points=[self.point(x,y),self.point(end_x,end_y)], color=list(color), opacity=alpha))

    def circle(self, x, y, radius, color, alpha=1):
        self.ellipse(x,y,radius,radius,color,alpha)

    def ellipse(self, x, y, rx, ry, color, alpha=1, fill=True, stroke_width=1, axis_x=None, axis_y=None, **options):
        u,v=axis_x or (rx,0),axis_y or (0,ry)
        self.add(dict(kind="ellipse",center=self.point(x,y),axis_x=[u[0]/self.world_width,-u[1]/self.world_height],axis_y=[v[0]/self.world_width,-v[1]/self.world_height],color=list(color),opacity=alpha,fill=fill,stroke_width=stroke_width/math.sqrt(self.world_width*self.world_height),**options))

    def path(self, commands, color, alpha=1, fill=True, stroke_width=1, **options):
        transformed=[(c[0],*(value for i in range(1,len(c),2) for value in self.point(c[i],c[i+1]))) for c in commands]
        self.add(dict(kind="path",commands=transformed,color=list(color),opacity=alpha,fill=fill,stroke_width=stroke_width/math.sqrt(self.world_width*self.world_height),**options))

    def screen_position(self,x,y):
        return (x-self.x)/self.world_units_per_pixel,(y-self.y)/self.world_units_per_pixel

    def world_position(self,x,y):
        return self.x+x*self.world_units_per_pixel,self.y+y*self.world_units_per_pixel

    def screen_pixel(self,x,y,color,alpha=1):
        self.rectangle(*self.world_position(x,y),self.world_units_per_pixel,self.world_units_per_pixel,color,alpha)

    def pixel(self,x,y,color,alpha=1):
        self.rectangle(x,y,self.world_units_per_pixel,self.world_units_per_pixel,color,alpha)


def capture_object(renderer, data, pending):
    from editor.level_data import validate_document
    from engine.render import draw_entity
    document=validate_document(data["document"])
    section=next(section for section in document["levels"] if section["id"]==data["level"])
    record=next(item for item in section["objects"] if item["id"]==data["object"])
    name=record.get("artwork_past" if data.get("timeline")=="lab" else "artwork_present") or record.get("artwork")
    if name in pending:
        result=pending[name]
        from editor.entity_catalog import CATALOG
        base_class=record.get("entity_class") or CATALOG.get(record["type"],{}).get("class")
        return {"shapes":copy.deepcopy(result.get("editable_shapes",result["shapes"])),"aspect":result["aspect"],"width":record["art_width"],"height":record["art_height"],"entity_class":base_class}
    if record["type"] in ("terrain","particles","wire") or record.get("entity_class")=="Terrain":
        raise ValueError("Use the terrain, particle or wire controls for this object.")
    game=renderer.prepare(document,data["level"],data.get("timeline","moss"))
    game.elapsed_time=2
    entity=next(item for item in game.entities if getattr(item,"editor_id",None)==record["id"])
    width,height=max(.1,entity.width),max(.1,entity.height)
    canvas=ArtCapture(entity.x,entity.y,width,height)
    draw_entity(game,entity,canvas)
    # An isolated vector drawing cannot show props or background entities that
    # overlap it in play. Include a reference using the actual game renderer.
    import base64
    from engine.render import Canvas
    from editor.rendering import png_image
    units=max(.25,(width+24)/360,(height+24)/260)
    reference=Canvas(min(480,math.ceil((width+24)/units)),min(320,math.ceil((height+24)/units)),entity.x-12,entity.y-12,(65,112,125),units)
    game.render_frame(reference)
    nearby=[{"id":item.editor_id,"label":type(item).__name__+" — "+item.editor_id}
            for item in game.entities if getattr(item,"editor_id",None)
            and abs(item.x-entity.x)<max(width,30)+12 and abs(item.y-entity.y)<max(height,20)+12]
    return {"shapes":canvas.shapes,"width":width,"height":height,"aspect":width/height,
            "reference":"data:image/png;base64,"+base64.b64encode(png_image(reference)).decode(),"nearby":nearby,"entity_class":getattr(entity,"editor_base_class",type(entity).__name__)}


def compile_art(data):
    from tools.artwork.convert_svg import function_source
    from editor.python_artwork import DrawingPreview
    shapes=copy.deepcopy(data["shapes"])
    if not isinstance(shapes,list) or len(shapes)>5000:
        raise ValueError("Artwork must contain at most 5000 shapes.")
    aspect=data.get("aspect",1)
    if not isinstance(aspect,(int,float)) or not math.isfinite(aspect) or not .001<aspect<1000:
        raise ValueError("Invalid artwork aspect ratio.")
    expanded=[]
    for shape in shapes:
        if shape.get("kind") not in ("path","ellipse","polygon","line"):
            raise ValueError("Unknown artwork primitive.")
        for key in ("color","stroke"):
            rgb=shape.get(key)
            if rgb is not None and (not isinstance(rgb,(list,tuple)) or len(rgb)!=3 or any(type(channel) is not int or not 0<=channel<=255 for channel in rgb)):
                raise ValueError("Choose an RGB color from 0 to 255.")
        opacity=shape.get("opacity",1)
        if not isinstance(opacity,(int,float)) or not math.isfinite(opacity) or not 0<=opacity<=1:
            raise ValueError("Opacity must be between 0 and 1.")
        # Only finite numeric geometry reaches the Python source generator.
        def coordinates(value):
            if isinstance(value,(list,tuple)):
                for item in value:coordinates(item)
            elif isinstance(value,str):
                if value not in ("M","L","Q","C","Z"):raise ValueError("Unknown path command.")
            elif not isinstance(value,(int,float)) or not math.isfinite(value):
                raise ValueError("Invalid artwork coordinate.")
        for key in ("points","commands","center","axis_x","axis_y"):
            if key in shape:coordinates(shape[key])
        base=dict(shape)
        stroke=base.pop("stroke",None)
        expanded.append(base)
        if stroke is not None:
            outline=dict(base,color=stroke,fill=False,opacity=shape.get("stroke_alpha",1))
            outline.pop("gradient",None)
            expanded.append(outline)
    name="draw_edited_"+uuid.uuid4().hex[:12]
    code=function_source(name,expanded)
    namespace={}
    exec(compile(code,"<edited artwork>","exec"),namespace)
    preview=DrawingPreview(aspect)
    namespace[name](preview,0,0,aspect,1)
    from engine.content.vector_artwork import Recorder
    vector=Recorder();namespace[name](vector,0,0,1,1)
    return {"vector_calls":vector.calls,"name":name,"aspect":aspect,"code":code,"shapes":preview.shapes,"editable_shapes":shapes,"replace_class":data.get("replace_class"),"timeline":data.get("timeline")}
