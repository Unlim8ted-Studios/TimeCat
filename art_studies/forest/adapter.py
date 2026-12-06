"""Visual-only bridge between authored Draw graphs and the forest renderer."""
import atexit
from collections import OrderedDict
import hashlib
import json

_cached=None
_key=None
_last_frame=None
_last_pose=None
_renderers=OrderedDict()
_frames={}
_styles={}


def close():
    global _cached,_key,_last_frame,_last_pose
    for renderer in _renderers.values():renderer.close()
    if _cached is not None and _cached not in _renderers.values():_cached.close()
    _renderers.clear();_frames.clear();_styles.clear()
    _cached=_key=_last_frame=_last_pose=None


atexit.register(close)


def draw(canvas,game,owner,*,seed=612,camera_scale=.01,wind_speed=1,storm=0,collapse=0,impact=(0,0)):
    global _cached,_key,_last_frame,_last_pose
    from .renderer import create_renderer,Camera
    width,height=int(canvas.width),int(canvas.height)
    style=getattr(owner,'forest_style',None)
    gpu=getattr(game,'preferences',{}).get('gpu',True)
    # A cached frame is presentation state; this never touches entities, level
    # records, collision surfaces, camera positions or game simulation clocks.
    style_key=None
    if style is not None:
        cached_style=_styles.get(id(style))
        if cached_style is None:
            cached_style=(style,hashlib.sha256(json.dumps(style,sort_keys=True).encode()).hexdigest())
            if len(_styles)>8:_styles.clear()
            _styles[id(style)]=cached_style
        style_key=cached_style[1]
    key=(width,height,int(seed),style_key,bool(gpu))
    if key!=_key:
        if key not in _renderers:
            _renderers[key]=create_renderer(width,height,int(seed),gpu=gpu,style=style)
            if len(_renderers)>3:
                expired,renderer=_renderers.popitem(last=False);renderer.close();_frames.pop(expired,None)
        _cached=_renderers[key];_renderers.move_to_end(key);_key=key
        _last_pose,_last_frame=_frames.get(key,(None,None))
    game._forest_gpu_visuals=_cached.backend=='GPU'
    anchor_x=getattr(owner,'camera_origin_x',0);anchor_y=getattr(owner,'camera_origin_y',0)
    camera=getattr(game,'camera',None)
    x=(((canvas.x+canvas.world_width*.5)-anchor_x)*camera_scale+getattr(owner,'camera_start',-6.6)) if camera else 0
    y=((canvas.y+canvas.world_height*.5)-anchor_y)*camera_scale if camera else 0
    x=max(-8,min(8,x));y=max(-2,min(2,y))
    elapsed=getattr(game,'elapsed_time',0)*wind_speed
    storm=max(0,min(1,float(storm)));collapse=max(0,float(collapse))
    flash=max(0,float(getattr(game,'flash_time',0)))
    atmosphere={'storm':storm,'sunlight':1-storm,'collapse':collapse,'flash':flash}
    if camera and collapse:
        sx=(impact[0]-canvas.x)/canvas.world_width*960
        sy=540-(impact[1]-canvas.y)/canvas.world_height*540
        atmosphere.update(collapse_center=(sx-480)*12/710+x,burst_origin=(sx,sy))
    pose=(x,y,elapsed,storm,collapse,flash,tuple(impact))
    if _last_frame is None or pose!=_last_pose:
        _last_frame=(_cached.render(Camera(x,y),elapsed,atmosphere=atmosphere)if _cached.backend=='GPU'else _cached.render(Camera(x,y),elapsed));_last_pose=pose
        _frames[key]=(_last_pose,_last_frame)
    if hasattr(canvas,'surface') and hasattr(canvas,'pg'):
        image=canvas.pg.image.frombuffer(_last_frame.tobytes(),(width,height),'RGB')
        canvas.surface.blit(image,(0,0))
    else:
        # Terminal and grid previews remain supported at their own dimensions.
        canvas.pixels=[[tuple(pixel)for pixel in row]for row in _last_frame[::-1].tolist()]


_house_surface=None
_house_pixels=None


def draw_house(canvas,game,entity,*,seed=53,wall_color=(139,111,63),roof_color=(43,66,55)):
    global _cached,_key,_house_surface,_house_pixels
    if not hasattr(canvas,'surface') or not hasattr(canvas,'pg'):return False
    from .renderer import create_renderer
    if _cached is None:
        _cached=create_renderer(int(canvas.width),int(canvas.height),gpu=getattr(game,'preferences',{}).get('gpu',True))
        _key=None
    if _cached.backend!='GPU':return False
    left,top=canvas.project(entity.x,entity.y+entity.height)
    right,bottom=canvas.project(entity.x+entity.width,entity.y)
    width,height=right-left,bottom-top
    if width<=0 or height<=0:return True
    # Render only the visible portion, at native resolution. A close camera or
    # large window must never replace the house with its legacy vector drawing.
    x0,y0=max(0,round(left)),max(0,round(top))
    x1,y1=min(canvas.width,round(right)),min(canvas.height,round(bottom))
    if x1<=x0 or y1<=y0:return True
    size=(x1-x0,y1-y0)
    bounds=((x0-left)/width,1-(y1-top)/height,(x1-left)/width,1-(y0-top)/height)
    from .house import furnishings
    objects,hidden=furnishings(game,entity)
    rgba=_cached.render_house(*size,seed,wall_color,roof_color,uv_bounds=bounds,objects=objects)
    canvas.painterly_hidden_entities=getattr(canvas,'painterly_hidden_entities',set())|hidden
    if _house_pixels is not rgba:
        _house_surface=canvas.pg.image.frombuffer(rgba.tobytes(),size,'RGBA');_house_pixels=rgba
    canvas.surface.blit(_house_surface,(x0,y0))
    return True
