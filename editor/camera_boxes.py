"""Two-box camera authoring: activation region and destination view rectangle."""
def target_bounds(record):
    settings=record.get('settings',{});zoom=settings.get('zoom',1.5)
    width=settings.get('target_width',0) or 80*zoom;height=settings.get('target_height',0) or 36*zoom
    width=max(.5,width);height=max(.5,height)
    x=settings.get('target_x');y=settings.get('target_y')
    if x is None:x=record['x']+settings.get('width',25)/2-width/2
    if y is None:y=record['y']+settings.get('height',20)/2-height/2
    return x,y,width,height

def handles(rect):
    x,y,w,h=rect
    return [('left bottom',x,y),('right bottom',x+w,y),('left top',x,y+h),('right top',x+w,y+h),
            ('left',x,y+h/2),('right',x+w,y+h/2),('bottom',x+w/2,y),('top',x+w/2,y+h)]

def edit(record,rect,start,point,side):
    x,y,w,h=rect;px,py=point
    if side=='move':x+=px-start[0];y+=py-start[1]
    else:
        right=x+w;top=y+h
        if 'left' in side:x=min(px,right-.5)
        if 'right' in side:right=max(px,x+.5)
        if 'bottom' in side:y=min(py,top-.5)
        if 'top' in side:top=max(py,y+.5)
        w=right-x;h=top-y
    record.setdefault('settings',{}).update(target_x=x,target_y=y,target_width=w,target_height=h)

def draw(editor,record):
    pg=editor.pg;rect=target_bounds(record);x,y,w,h=rect
    corners=[editor.world_screen(px,py) for px,py in ((x,y),(x+w,y),(x+w,y+h),(x,y+h))]
    pg.draw.lines(editor.screen,'#80d6f0',True,corners,2)
    for side,px,py in handles(rect):
        sx,sy=editor.world_screen(px,py);pg.draw.rect(editor.screen,'#80d6f0',(sx-4,sy-4,8,8))
    cx,cy=editor.world_screen(x+w/2,y+h/2)
    pg.draw.rect(editor.screen,'#102c36',(cx-7,cy-7,14,14))
    pg.draw.rect(editor.screen,'#80d6f0',(cx-7,cy-7,14,14),2)
    pg.draw.line(editor.screen,'#80d6f0',(cx-4,cy),(cx+4,cy),1)
    pg.draw.line(editor.screen,'#80d6f0',(cx,cy-4),(cx,cy+4),1)
    editor.label('Camera view - drag center / resize edges' ,editor.world_screen(x,y+h+2),'#80d6f0',small=True)
    editor.label('Trigger area',editor.world_screen(record['x'],record['y']+record.get('settings',{}).get('height',20)+1),'#e9e3a7',small=True)
