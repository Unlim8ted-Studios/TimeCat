"""Map live, editable house objects to painterly material shapes."""
KINDS={'apple':1,'bread':2,'fish':3,'pot':4,'book':5,'bottle':6,'cup':7}


def furnishings(game,house):
    records=[]
    hidden=set()
    for entity in sorted(getattr(game,'entities',()),key=lambda e:getattr(e,'layer',0)):
        if entity.dead or not house.x-8<=entity.x<=house.x+house.width:
            continue
        name=type(entity).__name__
        kind=0
        extra=0.
        if name=='HouseProp':kind=KINDS.get(entity.kind,4)
        elif name=='HouseFurniture':
            kind=10 if entity.shelf else 11
            extra=getattr(entity,'floor',house.y+8)-house.y
        elif name=='HangingLamp':kind=12;extra=getattr(entity,'swing',0)
        elif name=='WoodFloor':hidden.add(id(entity));continue
        elif name=='CollisionObject' and house.y<=entity.y and entity.y+entity.height<=house.y+house.height:
            kind=13
        elif name=='ColorBlock' and house.y<=entity.y and entity.y+entity.height<=house.y+house.height:
            kind=14
        if not kind:continue
        if len(records)>=64:continue
        records.append((entity.x-house.x,entity.y-house.y,entity.width,entity.height,
            kind,float(getattr(entity,'seed',0)),float(getattr(entity,'angle',0)),extra))
        hidden.add(id(entity))
    return tuple(records[:64]),hidden
