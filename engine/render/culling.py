"""Conservative visual bounds for vertically stacked puzzle rooms."""

def visible(entity,canvas):
    if getattr(entity,'screen_space',False):return True
    kind=type(entity).__name__
    margins={'DungeonBlock':2,'TimelineBlock':2,'Door':9,'Box':2,
             'PressurePlate':2,'ColorBlock':2,'CollisionObject':2,'Piston':27}
    margin=getattr(entity,'draw_margin',margins.get(kind,40))
    if any(getattr(entity,key,None) for key in ('artwork','artwork_past','artwork_present')):
        margin=max(margin,40)
    if hasattr(entity,'visual_bounds'):
        x,y,w,h=entity.visual_bounds
        return x+w>=canvas.x-margin and x<=canvas.x+canvas.world_width+margin and y+h>=canvas.y-margin and y<=canvas.y+canvas.world_height+margin
    width=max(entity.width,getattr(entity,'art_width',entity.width))
    height=max(entity.height,getattr(entity,'art_height',entity.height))
    return (entity.x+width>=canvas.x-margin and entity.x<=canvas.x+canvas.world_width+margin
            and entity.y+height>=canvas.y-margin and entity.y<=canvas.y+canvas.world_height+margin)
