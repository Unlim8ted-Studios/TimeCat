"""Save artwork through vector resources and authored graphs, not code graphs."""
import copy
import inspect
from pathlib import Path
from engine.content.files import read,write


def draw_graph(resource,frames=1):
    nodes=[{'id':'draw','op':'event.draw','name':'Draw artwork','inputs':{}},
           {'id':'actor','op':'entity.self','name':'This artwork instance','inputs':{}},
           {'id':'frame','op':'animation.sample_frame','name':'Select animation frame','inputs':{'frames':frames}},
           {'id':'render','op':'draw.vector_asset','name':'Draw vector resource','inputs':{'asset':resource}}]
    links=[{'from':['draw','exec'],'to':['render','exec']},{'from':['actor','value'],'to':['render','entity']},{'from':['frame','value'],'to':['render','frame']}]
    for key,property in [('time','animation_time'),('fps','fps'),('offset','frame'),('loop','loop')]:
        nodes.append({'id':key,'op':'entity.get','name':property.replace('_',' ').capitalize(),'inputs':{'property':property}})
        links.extend([{'from':['actor','value'],'to':[key,'entity']},{'from':[key,'value'],'to':['frame',key]}])
    graph={'nodes':nodes,'links':links,'authoring':'shared_template'}
    from editor.project import arrange_graph
    arrange_graph(graph);return graph


def calls(result):
    if 'vector_calls' in result:return copy.deepcopy(result['vector_calls'])
    from engine.content.vector_artwork import Recorder
    namespace={};exec(compile(result['code'],'<artwork import>','exec'),namespace)
    function=next(value for value in namespace.values() if inspect.isfunction(value))
    recorder=Recorder();function(recorder,0,0,1,1);return recorder.calls


def save(pending,root):
    root=Path(root)
    for name,result in pending.items():
        if not name.isidentifier():raise ValueError('Invalid artwork name')
        resource='drawing'
        metadata={'label':name,'source':'editor','frames':1,'animated':False,'aspect':result.get('aspect',1)}
        drawing={'frames':[calls(result)]}
        data={'format':'timecat','version':1,'kind':'entity','id':name,'official':False,
              'public':{'name':name,'properties':{}},'blueprint':{'authoring':'shared_template','template':'imported_vector_artwork','base':'ArtworkEntity','inherit_constructor':True},
              'artwork':{'resources':{resource:drawing},'metadata':metadata},'graphs':{'draw':draw_graph(resource)}}
        path=root/'content/entities/artwork'/(name.lower()+'.timecat');path.parent.mkdir(parents=True,exist_ok=True);write(path,data)
        index_path=root/'content/entities/_index.timecat';index=read(index_path);relative=path.relative_to(root/'content/entities').as_posix()
        if relative not in index['definitions']:index['definitions'].append(relative);write(index_path,index)


def replace_imported(pending,root):
    """Return False when legacy behavior still needs a dedicated manual rewrite."""
    from editor.project import definition_path
    changes=[]
    for result in pending.values():
        path=definition_path(result['replace_class'],root)
        data=read(path) if path else {}
        if not data.get('artwork'):return False
        changes.append((result,data,path))
    for result,data,path in changes:
        timeline=result.get('timeline')
        if timeline not in ('lab','moss'):raise ValueError('Choose a timeline')
        artwork=data['artwork']
        if artwork.get('resource'):
            resource=read(Path(root)/artwork.pop('resource'));artwork['resources']={'drawing':resource}
        resources=artwork.get('resources',{})
        if not resources:return False
        resource=resources[result.get('artwork_variant',next(iter(resources)))];resource.setdefault('variants',{})[timeline]={'frames':[calls(result)]};write(path,data)
    return True
