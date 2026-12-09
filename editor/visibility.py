"""Authored era visibility shared by schematic drawing and hit testing."""


def visible(record,timeline,level,lookup=None):
    eras=record.get('timelines',['lab','moss'])
    if record.get('type')=='box' and record.get('timebox'):eras=[record.get('timeline','moss')]
    if timeline not in eras:return False
    if record.get('type')=='wire':
        for field in ('source','target'):
            identifier=record.get(field)
            if identifier is None:continue
            endpoint=lookup.get(identifier) if lookup is not None else next((item for item in level.get('objects',[]) if item.get('type')!='wire' and identifier in (item.get('id'),item.get('name'))),None)
            if endpoint is not None and not visible(endpoint,timeline,level,lookup):return False
    return True


def apply_preview(game,timeline,revision=None):
    """Select an era without advancing AI or cutscenes in the editor."""
    scene=game.dungeon
    if scene is None:return
    scene.timeline=timeline
    for entity in game.entities:
        if hasattr(entity,'timelines'):
            entity.enabled=timeline in entity.timelines and not getattr(entity,'collected',False)
    objects=scene.puzzles.level_objects
    stamp=(id(scene.layout),id(objects),len(game.entities),revision)
    if revision is not None and getattr(game,'_editor_visibility_revision',None)==stamp:return
    for level in scene.layout:
        lookup={}
        for record in level.get('objects',[]):
            if record.get('type')=='wire':continue
            for key in ('id','name'):
                if record.get(key) is not None:lookup.setdefault(record[key],record)
        for record in level.get('objects',[]):
            entity=objects.get(record['id'])
            if entity is not None:entity.editor_timelines=tuple(era for era in ('lab','moss') if visible(record,era,level,lookup))
    game._editor_visibility_revision=stamp if revision is not None else None
