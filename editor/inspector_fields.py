"""Structured property paths shared by object and node inspectors."""
PRESERVE={'route','timeline','timelines','active_timelines','editor_timelines','exit_timeline'}


def fields(values):
    def walk(value,path):
        if isinstance(value,dict) and value:
            for key,item in value.items():yield from walk(item,path+(key,))
        elif isinstance(value,(list,tuple)) and value and not (len(path)==1 and path[0] in PRESERVE):
            for index,item in enumerate(value):yield from walk(item,path+(index,))
        else:yield (path[0] if len(path)==1 else path),value
    for key,value in values.items():yield from walk(value,(key,))


def label(path):
    return ' / '.join(str(part+1) if isinstance(part,int) else part.replace('_',' ').capitalize() for part in (path if isinstance(path,tuple) else (path,)))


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
