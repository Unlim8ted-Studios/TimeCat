"""Typed level properties shared by native forms and the world inspector."""
import copy
import math


def values(level):
    return {'auto_bounds':level.get('auto_bounds',True),'name':level['name'],'left':level['left'],'right':level['right'],'width':level['right']-level['left'],
            'floor':level['floor'],'checkpoint_x':level['checkpoint'][0],'checkpoint_y':level['checkpoint'][1],
            **{'visual:'+key:level.get('visuals',{}).get(key,0) for key in ('decay','vegetation')},
            **{'ref:'+key:value for key,value in level.get('refs',{}).items()}}


def apply(level,changes):
    result=copy.deepcopy(level)
    for key,value in changes.items():
        if key=='auto_bounds':result['auto_bounds']=bool(value);continue
        if key in ('name','checkpoint_name'):result['name']=str(value);continue
        if key.startswith('ref:'):
            name=key[4:];reference='' if value is None else str(value).strip()
            if reference:result.setdefault('refs',{})[name]=reference
            else:result.setdefault('refs',{}).pop(name,None)
            continue
        if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value):raise ValueError(key+' must be a finite number')
        if key.startswith('visual:'):

            field=key.split(':',1)[1]
            if field not in ('decay','vegetation') or not 0<=value<=1:raise ValueError('Visual intensity must be between zero and one')
            result.setdefault('visuals',{})[field]=value
        elif key=='width':
            if value<=0:raise ValueError('Level width must be positive')
            result['right']=result['left']+value
        elif key.startswith('checkpoint_'):result['checkpoint'][0 if key.endswith('x') else 1]=value
        elif key in ('left','right','floor'):result[key]=value
        else:raise ValueError('Unknown level property: '+key)
    if result['right']<=result['left']:raise ValueError('Left edge must be before right edge')
    level.clear();level.update(result)
