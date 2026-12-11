"""Shared native workshop typography and colors."""
import io
import json


def apply_theme(pg,manager):
    regular=pg.font.match_font('segoeui') or pg.font.match_font('arial')
    code=pg.font.match_font('consolas') or pg.font.match_font('couriernew')
    from engine.web import enabled
    if enabled():
        from importlib.resources import files
        fallback=str(files('pygame_gui.data')/'FiraCode-Regular.ttf')
        regular=regular or fallback;code=code or fallback
    font={'name':'workshop','size':'13','regular_path':regular}
    theme={'defaults':{'colours':{'normal_bg':'#243537','hovered_bg':'#3b5350','disabled_bg':'#172326',
           'selected_bg':'#bddaa3','active_bg':'#bddaa3','selected_text':'#17251c','active_text':'#17251c',
           'normal_text':'#d9e7df','hovered_text':'#f0f6e5','normal_border':'#405b59','hovered_border':'#99baa1'}},
           'button':{'misc':{'shape':'rounded_rectangle','shape_corner_radius':'4','border_width':'1'}}}
    for kind in ('button','label','text_entry_line','text_box','drop_down_menu','selection_list'):
        theme.setdefault(kind,{})['font']=font
        theme[kind].setdefault('misc',{})['text_horiz_alignment_padding']='6'
    theme['#documentation_body']={'font':{**font,'size':'16'},'misc':{'padding':'10,10'}}
    manager.get_theme().load_theme(io.StringIO(json.dumps(theme)))

    manager.add_font_paths('workshop_code',code)
    manager.preload_fonts([{'name':'workshop_code','point_size':13,'style':'regular'}])
    manager.preload_fonts([{'name':'workshop','point_size':size,'style':style} for size in (13,15,16,17,20,24) for style in ('regular','bold','italic') if not (size in (13,16) and style=='regular')])


def update_windows(manager):
    """Use a close glyph supported by the workshop font on every native dialog."""
    for widget in manager.get_sprite_group().sprites():
        close=getattr(widget,'close_window_button',None)
        if close is not None and close.text!='X':close.set_text('X')
