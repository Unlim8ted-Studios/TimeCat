"""Portable .timecat changes, including unsaved editor documents."""
import hashlib
import io
import json
from pathlib import Path,PurePosixPath
import zipfile


def allowed(name):
    path=PurePosixPath(name)
    return (not path.is_absolute() and '..' not in path.parts and '\\' not in name
            and path.suffix=='.timecat' and path.parts[:2] in (('content','levels'),('content','entities'))
            or name=='content/project.timecat')


def export_changes(root,baseline,projects=()):
    root=Path(root).resolve();documents={}
    for path in [*root.glob('content/levels/*.timecat'),*root.glob('content/entities/**/*.timecat'),root/'content/project.timecat']:
        if path.is_file():documents[path.relative_to(root).as_posix()]=path.read_bytes()
    for project in projects:
        try:name=Path(project.path).resolve().relative_to(root).as_posix()
        except ValueError:continue
        if allowed(name):documents[name]=(json.dumps(project.data,indent=2,ensure_ascii=False)+'\n').encode()
    changed={name:raw for name,raw in documents.items() if hashlib.sha256(raw).hexdigest()!=baseline.get(name)}
    deleted=sorted(name for name in baseline if allowed(name) and name not in documents)
    output=io.BytesIO()
    with zipfile.ZipFile(output,'w',zipfile.ZIP_DEFLATED) as archive:
        archive.writestr('changes.json',json.dumps({'format':'timecat-changes','version':1,'files':sorted(changed),'deleted':deleted}))
        for name,raw in changed.items():archive.writestr(name,raw)
    return output.getvalue(),len(changed)+len(deleted)


def import_changes(root,raw):
    root=Path(root).resolve();documents={};deleted=[]
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        if len(archive.infolist())>2048:raise ValueError('Too many changed files')
        if 'changes.json' in archive.namelist():
            metadata=json.loads(archive.read('changes.json'))
            deleted=metadata.get('deleted',[])
            if not isinstance(deleted,list) or any(not isinstance(name,str) or not allowed(name) for name in deleted):raise ValueError('Invalid deleted paths')
        total=0
        for item in archive.infolist():
            if item.filename=='changes.json':continue
            total+=item.file_size
            if not allowed(item.filename) or item.file_size>64*1024*1024 or total>128*1024*1024:raise ValueError('Invalid changes archive')
            data=archive.read(item);document=json.loads(data)
            if document.get('format')!='timecat' or document.get('version')!=1:raise ValueError('Unsupported content document')
            documents[item.filename]=data
    for name in [*documents,*deleted]:
        if root not in (root/name).resolve().parents:raise ValueError('Changes escape the project')
    for name in deleted:
        target=root/name
        if target.is_file():target.unlink()
    for name,data in documents.items():
        target=root/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(data)
    return len(documents)+len(deleted)
