"""Report manual node migration honestly; never rewrite any content."""
import argparse
from content.files import ROOT,read


def inventory(root=ROOT):
    manual=[];remaining=[]
    for folder in ('levels','entities'):
        for path in (root/folder).rglob('*.timecat'):
            data=read(path)
            if data.get('blueprint',{}).get('authoring')=='manual':manual.append(path.relative_to(root).as_posix())
            if data.get('logic',{}).get('format') in ('timecat.program','timecat.syntax'):
                remaining.append(path.relative_to(root).as_posix())
            for node in data.get('graph',{}).get('nodes',[]):
                if node.get('implementation',{}).get('format') in ('timecat.program','timecat.syntax'):
                    remaining.append(path.relative_to(root).as_posix()+' / '+node.get('name',node['id']))
    return {'manual':manual,'remaining':remaining}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check-manual',action='store_true')
    parser.add_argument('--list',action='store_true')
    options=parser.parse_args();result=inventory()
    print(str(len(result['manual']))+' manually authored entity blueprints; '+str(len(result['remaining']))+' implementation graphs still require manual migration.')
    if options.list:
        for name in result['remaining']:print(name)
    if options.check_manual and result['remaining']:raise SystemExit(1)


if __name__=='__main__':main()
