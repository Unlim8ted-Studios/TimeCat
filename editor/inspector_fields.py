"""Structured property paths shared by object and node inspectors."""
PRESERVE={'polygon_points','dirt_polygon','inputs','route','timeline','timelines','active_timelines','editor_timelines','exit_timeline'}


def fields(values):
    def walk(value,path):
        if 'color' in str(path[-1]).lower() and isinstance(value,(list,tuple)) and len(value) in (3,4) and all(isinstance(channel,(int,float)) for channel in value):
            yield (path[0] if len(path)==1 else path),value
        elif isinstance(value,dict) and value:
            for key,item in value.items():yield from walk(item,path+(key,))
        elif isinstance(value,(list,tuple)) and value and not (len(path)==1 and path[0] in PRESERVE or path[-1] in {'timeline','timelines','active_timelines','editor_timelines','exit_timeline'}):
            for index,item in enumerate(value):yield from walk(item,path+(index,))
        else:yield (path[0] if len(path)==1 else path),value
    for key,value in values.items():yield from walk(value,(key,))


def label(path):
    parts=path if isinstance(path,tuple) else (path,)
    ranges={'velocity_x','velocity_y','lifetime','gravity','rotation_speed','opacity','size'}
    return ' / '.join(('Minimum' if part==0 else 'Maximum') if isinstance(part,int) and index and parts[index-1] in ranges and part in (0,1) else str(part+1) if isinstance(part,int) else part.replace('_',' ').capitalize() for index,part in enumerate(parts))


def assign(mapping,path,value):
    path=path if isinstance(path,tuple) else (path,)
    def update(container,parts):
        key=parts[0]
        if isinstance(container,tuple):
            mutable=list(container);mutable[key]=update(mutable[key],parts[1:]) if len(parts)>1 else value
            return tuple(mutable)
        container[key]=update(container[key],parts[1:]) if len(parts)>1 else value
        return container
    update(mapping,path)
