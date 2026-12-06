"""Enable graph tracing only when its UI or an armed breakpoint needs it."""


def has_breakpoints(value):
    if isinstance(value,dict):
        if value.get('breakpoint') is True:return True
        return any(has_breakpoints(item) for key,item in value.items()
                   if key not in ('artwork','editor','blueprint','level'))
    if isinstance(value,list):return any(has_breakpoints(item) for item in value)
    return False


def trace_owners(editor):
    """Trace the displayed room/definition; armed breakpoints keep global scope."""
    if getattr(editor,'_armed_breakpoints',False):return None
    game=editor.game;data=editor.project.data
    if data.get('kind')=='entity':
        return {id(e) for e in game.entities if type(e).__name__==data.get('id')}
    level=editor.display_level or {}
    owners={id(e) for e in game.entities if getattr(e,'level_id',None)==level.get('id')}
    if game.cutscene is not None:owners.add(id(game.cutscene))
    scene=game.dungeon
    if scene is not None:
        owners.add(id(scene))
        owners.update(id(value) for value in vars(scene).values() if hasattr(value,'_timecat_contexts'))
    return owners
