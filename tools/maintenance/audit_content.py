"""Report manual node migration honestly; never rewrite any content."""
import argparse
from engine.content.files import ROOT,read


def inventory(root=ROOT):
    manual=[];templates=[];remaining=[];excluded=[]
    def inspect(value,label):
        if not isinstance(value,dict):return
        if value.get('migration_exempt',{}).get('reason'):
            excluded.append(label+' - '+value['migration_exempt']['reason'])
            return
        if value.get('format') in ('timecat.program','timecat.syntax'):
            remaining.append(label)
            return
        for key,item in value.items():
            if key=='libraries':
                for name,library in item.items():inspect(library,label+' / '+name)
            elif key=='classes':
                for name,definition in item.items():inspect(definition,label+' / '+name)
            elif key=='implementation':inspect(item,label)
            elif key=='logic':inspect(item,label)
            elif isinstance(item,dict):inspect(item,label)
            elif isinstance(item,list):
                for entry in item:
                    if isinstance(entry,dict):inspect(entry,label+' / '+entry.get('name',entry.get('id','node')) if entry.get('op')=='cutscene.definition' else label)
    for folder in ('content/levels','content/entities'):
        for path in (root/folder).rglob('*.timecat'):
            data=read(path)
            if data.get('blueprint',{}).get('authoring')=='manual':manual.append(path.relative_to(root).as_posix())
            if data.get('blueprint',{}).get('authoring')=='shared_template':templates.append(path.relative_to(root).as_posix())
            inspect(data,path.relative_to(root).as_posix())
    return {'manual':manual,'templates':templates,'remaining':remaining,'excluded':excluded}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check-manual',action='store_true')
    parser.add_argument('--list',action='store_true')
    options=parser.parse_args();result=inventory()
    print(str(len(result['manual']))+' manually authored entity blueprints; '+str(len(result['templates']))+' shared-template artwork definitions; '+str(len(result['remaining']))+' implementation graphs still require manual migration.')
    for name in result['excluded']:print('Excluded: '+name)
    if options.list:
        for name in result['remaining']:print(name)
    if options.check_manual and result['remaining']:raise SystemExit(1)


if __name__=='__main__':main()
