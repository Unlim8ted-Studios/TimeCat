"""Short world-aligned crossfades for checkpoint background changes only."""
import math


def transition(scene,game,canvas):
    # Capture before entities are drawn, so changing rooms cannot leave ghost
    # cats, boxes or foreground geometry behind. No extra scene is simulated.
    if not hasattr(canvas,'pixels'):return
    key=(scene.active_data['id'],scene.timeline,bool(getattr(scene,'restored',False)))
    previous=getattr(scene,'_background_frame',None);clock=game.elapsed_time
    if previous is not None and previous['key']!=key:
        if previous['key'][1:]==key[1:]:scene._background_fade=(previous,clock)
        else:scene._background_fade=None
    fade=getattr(scene,'_background_fade',None)
    if fade:
        old,start=fade;t=max(0,min(1,(clock-start)/.7));weight=t*t*(3-2*t)
        if t>=1:scene._background_fade=None
        else:
            scale=canvas.world_units_per_pixel;blends={}
            xs=[math.floor((canvas.x+(x+.5)*scale-old['x'])/old['scale']) for x in range(canvas.width)]
            for y,row in enumerate(canvas.pixels):
                oy=math.floor((canvas.y+(y+.5)*scale-old['y'])/old['scale'])
                if not 0<=oy<len(old['pixels']):continue
                source=old['pixels'][oy]
                for x,ox in enumerate(xs):
                    if 0<=ox<len(source):
                        a=source[ox];b=row[x]
                        if a==b:continue
                        pair=(a,b);color=blends.get(pair)
                        if color is None:
                            color=tuple(round(a[i]+(b[i]-a[i])*weight) for i in range(3));blends[pair]=color
                        row[x]=color
    scene._background_frame={'key':key,'x':canvas.x,'y':canvas.y,'scale':canvas.world_units_per_pixel,'pixels':[row[:] for row in canvas.pixels]}
