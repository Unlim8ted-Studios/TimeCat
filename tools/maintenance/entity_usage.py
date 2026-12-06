"""Find unreachable entity definitions without counting palette membership as use."""
import argparse
import ast
import json
from pathlib import Path
import re
import zipfile

from engine.content.files import ROOT,read,write


def inventory(root=ROOT,keep=()):
    root=Path(root).resolve();index=read(root/'content/entities/_index.timecat')
    definitions={}
    for relative in index['definitions']:
        data=read(root/'content/entities'/relative)
        if data['kind']=='entity':definitions[data['id']]=(relative,data)
    names=set(definitions)
    def references(value):
        text=value if isinstance(value,str) else json.dumps(value)
        return set(re.findall(r'\b[A-Za-z_]\w*\b',text))&names
    used=set(keep)&names
    for directory in ('engine','render','UI','content','compiler','editor'):
        for path in (root/directory).rglob('*.py'):
            text=path.read_text(encoding='utf-8-sig')
            if path.name=='entity_catalog.py':
                tree=ast.parse(text)
                tree.body=[node for node in tree.body if not isinstance(node,ast.Assign) or not any(isinstance(target,ast.Name) and target.id=='ACTORS' for target in node.targets)]
                text=ast.unparse(tree)
            used.update(references(text))
    for path in [root/'main.py',root/'engine/game.py',*(root/'content/levels').glob('*.timecat'),*(root/'content/entities').glob('_*.timecat')]:
        if not path.exists():continue
        data=read(path) if path.suffix=='.timecat' else path.read_text(encoding='utf-8-sig')
        if isinstance(data,dict):data={key:value for key,value in data.items() if key!='definitions'}
        used.update(references(data))
    while True:
        before=set(used)
        for name in list(used):used.update(references(definitions[name][1]))
        if before==used:break
    return definitions,used


def remove_unused(root,backup,keep=()):
    root=Path(root).resolve();backup=Path(backup).resolve()
    definitions,used=inventory(root,keep);unused=set(definitions)-used
    kept_resources={data['artwork']['resource'] for name,(_,data) in definitions.items() if name in used and data.get('artwork',{}).get('resource')}
    targets=[root/'content/entities'/definitions[name][0] for name in sorted(unused)]
    resources={data['artwork']['resource'] for name,(_,data) in definitions.items() if name in unused and data.get('artwork',{}).get('resource')}-kept_resources
    targets.extend(root/resource for resource in sorted(resources))
    allowed=[(root/'content/entities').resolve()]
    for path in targets:
        if not any(path.resolve().is_relative_to(directory) for directory in allowed):raise ValueError('Entity removal target is outside its content directory')
    snapshots={path:path.read_bytes() for path in targets}
    index_path=root/'content/entities/_index.timecat';index=read(index_path)
    report={'removed':{name:definitions[name][0] for name in sorted(unused)},'retained':sorted(used),'resources':sorted(resources)}
    backup.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(backup,'x',compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr('content/entities/_index.timecat',index_path.read_bytes())
        archive.writestr('removal-report.json',json.dumps(report,indent=2))
        for path,raw in snapshots.items():archive.writestr(path.relative_to(root).as_posix(),raw)
    with zipfile.ZipFile(backup) as archive:
        if archive.testzip() is not None:raise OSError('Entity backup verification failed')
    if any(path.read_bytes()!=raw for path,raw in snapshots.items()):raise FileExistsError('Content changed while preparing removal; retry')
    removed_paths={definitions[name][0] for name in unused}
    index['definitions']=[relative for relative in index['definitions'] if relative not in removed_paths]
    write(index_path,index)
    for path in targets:path.unlink()
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=ROOT)
    parser.add_argument('--keep',action='append',default=[])
    parser.add_argument('--remove',action='store_true')
    parser.add_argument('--backup',type=Path)
    options=parser.parse_args()
    if options.remove:
        if not options.backup:parser.error('--remove requires --backup')
        report=remove_unused(options.root,options.backup,options.keep)
        print('Removed',len(report['removed']),'entity definitions and',len(report['resources']),'unused artwork resources.')
    else:
        definitions,used=inventory(options.root,options.keep)
        print('\n'.join(sorted(set(definitions)-used)))


if __name__=='__main__':main()
