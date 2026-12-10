"""Compile official JSON content and a standalone Nuitka distribution.

python -m compiler --output dist/TimeCat
python -m compiler --generate-only --output dist/TimeCat
"""
import argparse
import ast
from concurrent.futures import ThreadPoolExecutor
from threading import Semaphore
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from engine.content.files import ROOT, read, user_root
from engine.content.levels import level_files
from compiler.generate import generated_source


class Obfuscate(ast.NodeTransformer):
    """Conservative local renaming preserves public properties and signatures."""
    def visit_FunctionDef(self,node):
        # Closures, global declarations, generators and reflection need stable bindings.
        excluded=(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef,ast.Lambda,ast.Global,ast.Nonlocal,ast.ListComp,ast.DictComp,ast.SetComp,ast.GeneratorExp,ast.ExceptHandler)
        nested=[part for statement in node.body for part in ast.walk(statement)]
        if not any(isinstance(part,excluded) for part in nested) and not any(isinstance(part,ast.Name) and part.id in ("locals","vars","eval","exec") for part in nested):
            parameters={arg.arg for arg in node.args.args+node.args.posonlyargs+node.args.kwonlyargs}
            if node.args.vararg:parameters.add(node.args.vararg.arg)
            if node.args.kwarg:parameters.add(node.args.kwarg.arg)
            names=sorted({part.id for part in nested if isinstance(part,ast.Name) and isinstance(part.ctx,ast.Store)}-parameters)
            mapping={name:"_v"+str(index) for index,name in enumerate(names)}
            for part in nested:
                if isinstance(part,ast.Name) and part.id in mapping:part.id=mapping[part.id]
        self.generic_visit(node)
        return node

    visit_AsyncFunctionDef=visit_FunctionDef

    def visit_Expr(self,node):
        if isinstance(node.value,ast.Constant) and isinstance(node.value.value,str):return None
        return self.generic_visit(node)

    def visit_ClassDef(self,node):
        self.generic_visit(node)
        if not node.body:node.body=[ast.Pass()]
        return node


def obfuscate(source):
    tree=Obfuscate().visit(ast.parse(source))
    # Removing an all-docstring function must still yield a valid body.
    for node in ast.walk(tree):
        if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) and not node.body:node.body=[ast.Pass()]
    return ast.unparse(ast.fix_missing_locations(tree))+"\n"


def work_root(destination):
    destination=Path(destination)
    return destination.parent/(destination.name+".build")


def stage(destination,root=ROOT):
    destination=Path(destination);source=work_root(destination)/"source";source.mkdir(parents=True,exist_ok=True)
    # Existing build directories may still contain the retired browser editor.
    for relative in ('editor/index.html','editor/server.py','editor/window.py','editor/web'):
        obsolete=(source/relative).resolve()
        if not obsolete.is_relative_to(source.resolve()):raise ValueError('Invalid staging cleanup path')
        if obsolete.is_dir():shutil.rmtree(obsolete)
        elif obsolete.exists():obsolete.unlink()
    modules={"entities_impl":"entities.tcat"};levels={};all_levels=[]
    from engine.content.modules import LIBRARIES
    for module in ("entities_impl",*LIBRARIES):
        (source/(module+".py")).write_text(obfuscate(generated_source(module,root,release=True)),encoding="utf-8")
    for path in level_files(Path(root)/'content/levels'):
        module="levels."+path.stem;modules[module]='content/levels/'+path.stem+".tcat";all_levels.append(module)
        data=read(path)
        if data["level"].get("scene")!="origin":levels[data["level"]["id"]]=module
        target=source/"levels"/(path.stem+".py");target.parent.mkdir(exist_ok=True)
        target.write_text(obfuscate(generated_source(module,root,release=True)),encoding="utf-8")
    engine_files=["main.py"]
    engine_files += [str(path.relative_to(root)) for package in ("engine","compiler","editor") for path in (Path(root)/package).rglob("*.py")]
    #engine_files += ["tools/__init__.py","tools/maintenance/pygame_full.py","tools/artwork/svg_shapes.py","tools/artwork/svg_paths.py","tools/artwork/convert_svg.py","tools/migration/migrate_timecat.py"] Is this line needed?
    engine_files += ["tools/__init__.py","tools/artwork/__init__.py"]+[str(path.relative_to(root)) for path in (Path(root)/"tools/artwork").glob("svg_*.py")]+["tools/artwork/convert_svg.py"]
    for filename in engine_files:
        path=source/filename;path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(obfuscate((Path(root)/filename).read_text(encoding="utf-8-sig")),encoding="utf-8")
    shutil.copytree(Path(root)/"content/branding/icons",source/"content/branding/icons",dirs_exist_ok=True)
    shutil.copytree(Path(root)/"content/docs",source/"content/docs",dirs_exist_ok=True)
    (source/"tools").mkdir(exist_ok=True)
    (source/"tools/release_smoke.py").write_text('''
def run():
    from engine.game import Game
    class Input:
        mouse_world=None
        shift_held=False
        def down(self,key):return False
        def just_pressed(self,key):return False
    for scene in ("forest","dungeon","boss","final_boss","warning","interference","temporal_core","truth","ending"):
        game=Game(Input(),80,36)
        game.start_scene(scene)
        game.update(1/120)
        game.render_frame()
    from compiler.audio import official_audio
    assert official_audio("LabBossLoop.wav")[:4]==b'OggS'
    print("Native release smoke passed: 9 scenes and authenticated audio")
''',encoding="utf-8")
    main=source/"main.py"
    text=main.read_text();text=text.replace("    main()", "    if '--release-smoke' in sys.argv:\n        from tools.release_smoke import run\n        run()\n    elif '--editor' in sys.argv:\n        from editor.native import main as edit\n        sys.argv.remove('--editor')\n        edit()\n    else:\n        main()")
    main.write_text(text,encoding="utf-8")
    manifest={"version":1,"editor":{"allow_official_project":False},"modules":modules,"levels":levels,"all_levels":all_levels,"files":{},
              "compiler_sha256":hashlib.sha256(b"".join((Path(root)/path).read_bytes() for path in ("compiler/generate.py","compiler/blueprints.py","compiler/pure_graphs.py","compiler/library_graphs.py","engine/content/modules.py","engine/content/cache.py","engine/content/vector_artwork.py","engine/content/ir.py","engine/content/program.py","engine/content/graph.py","engine/content/operations.py","engine/content/timeline.py"))).hexdigest(),
              "public_entities":[read(Path(root)/'content/entities'/filename).get("public",{"name":read(Path(root)/'content/entities'/filename)["id"]}) for filename in read(Path(root)/'content/entities/_index.timecat')["definitions"]]}
    (work_root(destination)/"plan.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
    return source,manifest


def keypair():
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives import serialization
    path=user_root()/"keys/official-signing.key";path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():return Ed25519PrivateKey.from_private_bytes(path.read_bytes())
    key=Ed25519PrivateKey.generate()
    with path.open("xb") as stream:stream.write(key.private_bytes(serialization.Encoding.Raw,serialization.PrivateFormat.Raw,serialization.NoEncryption()))
    return key


def sign(source,manifest,audio_key):
    from cryptography.hazmat.primitives import serialization
    key=keypair();payload=json.dumps(manifest,sort_keys=True,separators=(",",":")).encode()
    public=key.public_key().public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw).hex()
    (source/"_release_manifest.py").write_text("MANIFEST="+repr(manifest)+"\nPUBLIC_KEY="+repr(public)+"\nSIGNATURE="+repr(key.sign(payload).hex())+"\nAUDIO_KEY="+repr(list(audio_key))+"\n",encoding="utf-8")


def environment():
    env=dict(os.environ)
    temporary=(ROOT/".cache/build-temp").resolve()
    temporary.mkdir(parents=True,exist_ok=True)
    env.update(TEMP=str(temporary),TMP=str(temporary),TMPDIR=str(temporary))
    # Short cache paths avoid Windows MAX_PATH failures in GCC include traversal.
    cache=ROOT/"dist/nuitka-downloads"
    if cache.is_dir():env.setdefault("NUITKA_CACHE_DIR_DOWNLOADS",str(cache))
    return env


def nuitka(path,output,extra,log,memory_safe=False):
    command=[sys.executable,"-m","nuitka","--assume-yes-for-downloads","--jobs=1","--low-memory","--lto=no","--no-pyi-file","--output-dir="+str(output)]
    if os.name=="nt":command.append("--mingw64")
    command.extend(extra);command.append(str(path))
    Path(log).parent.mkdir(parents=True,exist_ok=True)
    env=environment()
    if memory_safe:
        # Nuitka appends CFLAGS after its own optimization flags. Large generated
        # modules benefit from bounded optimizer memory as well as smaller units.
        env['CFLAGS']=(env.get('CFLAGS','')+' -O1').strip()
    with Path(log).open("w",encoding="utf-8") as stream:
        result=subprocess.run(command,cwd=path.parent,stdout=stream,stderr=subprocess.STDOUT,env=env)
    if result.returncode:
        detail=Path(log).read_text(encoding='utf-8',errors='replace')
        reason='C compiler ran out of memory' if 'out of memory' in detail.lower() else 'Nuitka failed'
        raise RuntimeError(reason+'; see '+str(log))


def compile_content(source,destination,manifest,workers=2):
    large_modules=Semaphore(1)
    def build(item):
        name,relative=item
        path=source/(name.replace(".","/")+".py")
        output=work_root(destination)/"native"/name.replace(".","_");output.mkdir(parents=True,exist_ok=True)
        target=destination/relative
        fingerprint=hashlib.sha256(path.read_bytes()+sys.version.encode()+Path(__file__).read_bytes()).hexdigest()
        stamp=output/"fingerprint"
        if not target.exists() or not stamp.exists() or stamp.read_text()!=fingerprint:
            large=path.stat().st_size>200_000
            if large:large_modules.acquire()
            try:nuitka(path,output,["--mode=module"],work_root(destination)/"logs"/(name+".log"),memory_safe=large)
            finally:
                if large:large_modules.release()
            binaries=list(output.glob(path.stem+"*.pyd"))+list(output.glob(path.stem+"*.so"))
            if len(binaries)!=1:raise RuntimeError("Missing native module "+name)
            target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(binaries[0],target);stamp.write_text(fingerprint)
        print("Native content: "+relative,flush=True)
        return relative,{"sha256":hashlib.sha256(target.read_bytes()).hexdigest()}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        manifest["files"].update(pool.map(build,manifest["modules"].items()))


def compile_engine(source,destination,manifest):
    pyg = True  # Change to your logic

    extra = [
        "--mode=standalone",
    ]

    # Windows-specific options
    if os.name == "nt":
        extra.append("--output-filename=TimeCat.exe")
        extra.append(f"--windows-icon-from-ico={source / 'content/branding/icons/timecat.ico'}")
        if pyg:
            extra.append("--windows-console-mode=disable")
        else:
            extra.append("--windows-console-mode=enable")
    else:
        extra.append("--output-filename=TimeCat")
        if not pyg:
            #handle non-windows console behavior?
            pass

    if pyg:
        extra.extend(
        [
        "--include-package=pygame",
        "--include-package=pygame_gui",
        "--include-package-data=pygame_gui",
        ])

    # Cross-platform packages, modules, and data files
    extra.extend([
        "--include-package-data=i18n",
        "--include-package=cryptography",
        "--include-package=editor",
        "--include-package=engine.render",
        "--include-package=engine.mechanisms",
        "--include-module=compiler.generate",
        "--include-module=compiler.audio",
        "--include-package=resvg_py",
        "--include-package=engine.content",
        f"--include-data-files={source / 'content/branding/icons/timecat.png'}=content/branding/icons/timecat.png",
        f"--include-data-dir={source / 'content/docs'}=content/docs",
        "--include-module=_release_manifest",
        "--include-module=tools.release_smoke",
        "--nofollow-import-to=entities_impl",
        "--nofollow-import-to=compiler.release",
        "--nofollow-import-to=compiler.__main__",
        "--nofollow-import-to=nuitka",
        "--nofollow-import-to=pygame.tests",
        "--nofollow-import-to=pygame.examples",
    ])
    from engine.content.modules import LIBRARIES
    extra += ["--include-module="+name for name in LIBRARIES]
    # Dependencies imported only by .tcat modules are invisible to engine analysis.
    extra += ["--include-module="+path.stem for path in source.glob("*.py")
              if path.stem not in ("main","entities_impl","_release_manifest",*LIBRARIES)]
    extra += ["--nofollow-import-to="+name for name in manifest["all_levels"]]
    nuitka(source/"main.py",work_root(destination)/"engine",extra,work_root(destination)/"logs/engine.log")
    distribution=work_root(destination)/"engine/main.dist"
    if not distribution.is_dir():raise RuntimeError("Missing standalone distribution")
    # Keep Nuitka's supported standalone layout intact in Runtime. A small native
    # launcher supplies the installation root and preserves args and console.
    shutil.copytree(distribution,destination/"Runtime",dirs_exist_ok=True)
    # ABI3 wheels (including cryptography) import the stable-ABI forwarding DLL.
    # Store Python's dependency scanner can omit it from standalone output.
    stable_abi=Path(sys.base_prefix)/"python3.dll"
    if os.name=="nt" and stable_abi.is_file():shutil.copy2(stable_abi,destination/"Runtime/python3.dll")
    if os.name=="nt":compile_launcher(destination)
    else:
        launcher=destination/"TimeCat";launcher.write_text('#!/bin/sh\nexport TIMECAT_INSTALL_ROOT="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"\nexec "$TIMECAT_INSTALL_ROOT/Runtime/TimeCat" "$@"\n');launcher.chmod(0o755)


def compile_launcher(destination):
    import re
    candidates=list((ROOT/"dist/nuitka-downloads").glob("gcc/**/bin/gcc.exe"))
    if not candidates:
        from nuitka.utils.AppDirs import getCacheDir
        candidates=list(Path(getCacheDir("downloads")).glob("gcc/**/bin/gcc.exe"))
    if not candidates:raise RuntimeError("The downloaded MinGW compiler is needed for the native launcher")
    source=work_root(destination)/"launcher.c"
    source.write_text(r'''
#define UNICODE
#define _UNICODE
#include <windows.h>
#include <wchar.h>
int wmain(void){
    wchar_t root[32768],exe[32768],command[65536];
    GetModuleFileNameW(NULL,root,32768);*wcsrchr(root,L'\\')=0;
    SetEnvironmentVariableW(L"TIMECAT_INSTALL_ROOT",root);
    swprintf(exe,32768,L"%ls\\Runtime\\TimeCat.exe",root);
    wchar_t *args=GetCommandLineW();
    if(*args==L'"'){args++;while(*args&&*args!=L'"')args++;if(*args)args++;}
    else{while(*args&&*args!=L' ')args++;}
    swprintf(command,65536,L"\"%ls\" %ls",exe,args);
    STARTUPINFOW startup={0};startup.cb=sizeof(startup);PROCESS_INFORMATION process;
    if(!CreateProcessW(exe,command,NULL,NULL,TRUE,0,NULL,root,&startup,&process))return (int)GetLastError();
    WaitForSingleObject(process.hProcess,INFINITE);DWORD result;GetExitCodeProcess(process.hProcess,&result);
    CloseHandle(process.hThread);CloseHandle(process.hProcess);return (int)result;
}
''',encoding="utf-8")
    subprocess.run([str(candidates[0]),"-municode","-Os","-static",str(source),"-o",str(destination/"TimeCat.exe")],check=True,env=environment())


def build(destination,generate_only=False,workers=2):
    destination=Path(destination).resolve();destination.mkdir(parents=True,exist_ok=True)
    source,manifest=stage(destination)
    if generate_only:return source
    compile_content(source,destination,manifest,workers)
    from compiler.audio import pack
    audio_key=os.urandom(32);pack(ROOT/"content/audio",destination/"audio.tcat",audio_key)
    manifest["files"]["audio.tcat"]={"sha256":hashlib.sha256((destination/"audio.tcat").read_bytes()).hexdigest()}
    sign(source,manifest,audio_key)
    compile_engine(source,destination,manifest)
    print("Standalone release: "+str(destination),flush=True)
    return destination


def main(arguments=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,default=ROOT/"dist/TimeCat")
    parser.add_argument("--generate-only",action="store_true")
    parser.add_argument("--workers",type=int,default=2)
    options=parser.parse_args(arguments)
    print(build(options.output,options.generate_only,max(1,min(4,options.workers))))


if __name__=="__main__":main()
