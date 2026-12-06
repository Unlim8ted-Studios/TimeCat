"""Format .timecat JSON; the same formatting runs automatically on every save."""
import argparse
from pathlib import Path
from engine.content.files import read, write, formatted, revision


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths",nargs="*",type=Path,default=[Path('content/levels'),Path('content/entities'),Path("content/docs/examples")])
    parser.add_argument("--check",action="store_true")
    options=parser.parse_args();files=set()
    for path in options.paths:
        files.update(path.rglob("*.timecat") if path.is_dir() else [path])
    changed=0
    for path in sorted(files):
        stamp=revision(path)
        data=read(path)
        if path.read_text(encoding="utf-8")!=formatted(data):
            changed+=1
            if not options.check:write(path,data,stamp)
    print(f"{len(files)} .timecat files checked; {changed} "+("need formatting" if options.check else "formatted"))
    if options.check and changed:raise SystemExit(1)


if __name__=="__main__":main()
