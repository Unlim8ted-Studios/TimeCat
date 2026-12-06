"""Three-way document merging: independent edits merge, conflicting edits stop."""
import copy
import json

_MISSING=object()


def merge(base,current,edited,path='content'):
    if edited==base:return copy.deepcopy(current)
    if current==base or edited==current:return copy.deepcopy(edited)
    if all(isinstance(value,dict) for value in (base,current,edited)):
        result={}
        for key in dict.fromkeys([*base,*current,*edited]):
            a,b,c=(value.get(key,_MISSING) for value in (base,current,edited))
            if c is _MISSING:
                if a is _MISSING and b is not _MISSING:result[key]=copy.deepcopy(b)
                elif b is not _MISSING and b!=a:raise FileExistsError('Conflicting edits at '+path+'.'+key)
            elif b is _MISSING:
                if a is _MISSING:result[key]=copy.deepcopy(c)
                elif c!=a:raise FileExistsError('Conflicting deletion at '+path+'.'+key)
            elif a is _MISSING:
                if b!=c:raise FileExistsError('Conflicting additions at '+path+'.'+key)
                result[key]=copy.deepcopy(c)
            else:result[key]=merge(a,b,c,path+'.'+key)
        return result
    def keyed(value):return isinstance(value,list) and all(isinstance(item,dict) and isinstance(item.get('id'),str) for item in value) and len({item['id'] for item in value})==len(value)
    def links(value):return isinstance(value,list) and all(isinstance(item,dict) and 'from' in item and 'to' in item for item in value)
    if any(value for value in (base,current,edited)) and all(links(value) for value in (base,current,edited)):
        def key(item):return json.dumps([item['from'],item['to'],item.get('binding')],sort_keys=True)
        maps=[{key(item):item for item in value} for value in (base,current,edited)]
        values=merge(*maps,path=path)
        order=list(dict.fromkeys([key(item) for item in edited]+[key(item) for item in current]))
        return [values[k] for k in order if k in values]
    if all(keyed(value) for value in (base,current,edited)):
        maps=[{item['id']:item for item in value} for value in (base,current,edited)]
        values=merge(*maps,path=path)
        # Keep authored order; append independently added records deterministically.
        order=list(dict.fromkeys([item['id'] for item in edited]+[item['id'] for item in current]))
        return [values[key] for key in order if key in values]
    raise FileExistsError('Conflicting edits at '+path+'; reload this item before saving')
