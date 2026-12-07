"""Project library, release editing policy and local publication preferences."""
from pathlib import Path
import ast
import re
import uuid
from engine.content.files import read,write,user_root,ENGINE_ROOT


def official_editing_allowed():
    from engine.content.native import release_manifest
    manifest=release_manifest()
    return manifest is None or bool(manifest.get('editor',{}).get('allow_official_project',False))


def metadata(root):
    root=Path(root).resolve();path=root/'content/project.timecat'
    if path.exists():return read(path)
    return {'format':'timecat','version':1,'kind':'project','id':'timecat' if root==ENGINE_ROOT.resolve() else root.name,
            'name':'TimeCat' if root==ENGINE_ROOT.resolve() else root.name,'official':root==ENGINE_ROOT.resolve(),
            'publishing':{'visibility':'Private','allow_editing':False,'allow_redistribution':False,'require_attribution':True}}


def remembered_roots():
    path=user_root()/'project-library.timecat'
    if not path.exists():return []
    try:return [Path(root) for root in read(path).get('roots',[]) if isinstance(root,str)]
    except (OSError,ValueError):return []


def remember(root):
    root=Path(root).resolve()
    if root==ENGINE_ROOT.resolve():return
    roots=[str(root)]+[str(path) for path in remembered_roots() if path!=root]
    write(user_root()/'project-library.timecat',{'format':'timecat','version':1,'kind':'project','id':'project-library','name':'Project library','roots':roots[:30]})


def projects(directory=None):
    home=Path(directory or user_root()/'projects');result=[]
    official=metadata(ENGINE_ROOT);official['official']=True
    result.append({'root':ENGINE_ROOT,'metadata':official,'enabled':official_editing_allowed()})
    candidates=(sorted(home.iterdir()) if home.exists() else [])+([] if directory is not None else remembered_roots())
    seen={ENGINE_ROOT.resolve()}
    for root in candidates:
        root=root.resolve()
        if root in seen or not root.is_dir() or not (root/'content/levels').is_dir():continue
        seen.add(root);data=metadata(root)
        result.append({'root':root,'metadata':data,'enabled':not data.get('official') or official_editing_allowed()})
    return result


def ensure_editable(root):
    root=Path(root).resolve()
    if (root==ENGINE_ROOT.resolve() or metadata(root).get('official')) and not official_editing_allowed():
        raise ValueError('The TimeCat campaign cannot be edited in this release. Create or open your own project.')


def resolve_level(root):
    from engine.content.levels import level_files
    root=Path(root).resolve()
    ensure_editable(root)
    files=level_files(root/'content/levels')
    if not files:raise ValueError('This folder does not contain any .timecat levels.')
    return next((path for path in files if read(path)['level'].get('scene')!='origin'),files[0])


def create(name,directory=None):
    name=name.strip()
    if not name or len(name)>100:raise ValueError('Enter a project name between 1 and 100 characters.')
    slug=re.sub(r'[^a-zA-Z0-9_-]+','-',name).strip('-') or 'project'
    root=Path(directory or user_root()/'projects')/(slug+'-'+uuid.uuid4().hex[:8])
    root.mkdir(parents=True,exist_ok=False)
    (root/"content/audio").mkdir(parents=True)
    project={'format':'timecat','version':1,'kind':'project','id':uuid.uuid4().hex,'name':name,'official':False,
             'publishing':{'title':name,'description':'','visibility':'Private','allow_editing':False,'allow_redistribution':False,'require_attribution':True}}
    write(root/'content/project.timecat',project)
    level={'id':'chamber_1','name':'First chamber','left':0,'right':200,'floor':0,'checkpoint':[12,0],
           'objects':[{'id':'floor_1','type':'block','x':0,'y':-8,'width':200,'height':8,'timelines':['lab','moss']}]}
    from engine.level_regions import derive_polygon
    level['bounds_polygon']=derive_polygon(level)
    write(root/'content/levels/level1.timecat',{'format':'timecat','version':1,'kind':'level','module':'levels.level1','level':level,'graph':{'nodes':[],'links':[]}})
    from engine.content.examples import write_examples
    from engine.content.program import encode
    write_examples(root/'content/entities')
    write(root/'content/entities/_index.timecat',{'format':'timecat','version':1,'kind':'entity_index','definitions':['examplebutton.timecat','exampledoor.timecat'],'logic':encode(ast.parse(''))})
    return root


def save_publication(root,settings):
    """Store a draft only; publication services are not connected yet."""
    root=Path(root);data=metadata(root)
    if data.get('official') and not official_editing_allowed():raise ValueError('Publish your own project rather than the official TimeCat campaign.')
    if settings.get('visibility') not in ('Private','Unlisted','Public'):raise ValueError('Choose a valid visibility.')
    title=settings.get('title','').strip()
    if not title:raise ValueError('A project title is required.')
    if len(title)>200 or len(settings.get('description',''))>10000:raise ValueError('Title or description is too long.')
    for key in ('allow_editing','allow_redistribution','require_attribution'):
        if not isinstance(settings.get(key),bool):raise ValueError('Sharing controls must be on or off.')
    allowed=('title','description','visibility','allow_editing','allow_redistribution','require_attribution')
    publication_id=data.get('publishing',{}).get('publication_id')
    data['publishing']={key:settings[key] for key in allowed}
    if publication_id:data['publishing']['publication_id']=publication_id
    data['publishing']['title']=title
    data['publishing']['status']='draft'
    write(root/'content/project.timecat',data)
    return data
