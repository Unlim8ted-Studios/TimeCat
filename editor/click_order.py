"""Order the campaign by clicking level shapes in the world overview."""
from engine.level_regions import contains_level


def hit(spatial,position):
    x,y=spatial.map_point(position)
    hits=[(path,level) for path,level in spatial.sections() if contains_level(level,x,y-(180 if level.get('scene')=='origin' else 0))]
    return min(hits,key=lambda item:abs(y-(item[1]['checkpoint'][1]+(180 if item[1].get('scene')=='origin' else 0))),default=None)


def begin(editor):
    if not editor.spatial.map:editor.spatial.toggle_map()
    editor.spatial.mode='click_order';editor.spatial._order_clicks=[]
    editor.status='Click levels in campaign order. Enter applies; Backspace removes last; Esc cancels.'


def process(spatial,event):
    editor=spatial.editor;pg=editor.pg
    if spatial.mode!='click_order':return False
    if event.type==pg.KEYDOWN:
        if event.key==pg.K_ESCAPE:spatial.mode='select';editor.status='Order changes cancelled';return True
        if event.key==pg.K_BACKSPACE:
            if spatial._order_clicks:spatial._order_clicks.pop()
            return True
        if event.key in (pg.K_RETURN,pg.K_KP_ENTER):
            from editor.level_order import save_order
            old=[p for p,l in spatial.sections()];chosen=spatial._order_clicks
            save_order(editor.project.root,chosen+[p for p in old if p not in chosen])
            spatial.mode='select';spatial.sections(force=True)
            if editor.ui:editor.ui.refresh_panels(force=True)
            editor.status='Saved clicked level order';return True
    if event.type==pg.MOUSEBUTTONDOWN and event.button==1 and editor.regions()[0].collidepoint(event.pos):
        found=hit(spatial,event.pos)
        if found:
            path,level=found
            if path not in spatial._order_clicks:spatial._order_clicks.append(path)
            editor.status=f"{len(spatial._order_clicks)} levels ordered. Click next; Enter applies; Backspace undoes."
        return True
    return False
