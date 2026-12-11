"""Single-file browser builds using the Pygbag CPython/Pygame runtime.

python -m compiler --target html --dev --output dist/TimeCat-dev.html
python -m compiler --target html --playtest --output dist/TimeCat-playtest.html
"""
import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

from engine.content.files import ROOT

RUNTIME='https://pygame-web.github.io/archives/0.9/'


def _audio(path,cache,ffmpeg):
    digest=hashlib.sha256(path.read_bytes()+b'vorbis-web-v1').hexdigest()
    target=cache/(digest+'.ogg')
    if not target.exists():
        target.parent.mkdir(parents=True,exist_ok=True)
        result=subprocess.run([ffmpeg,'-hide_banner','-loglevel','error','-y','-i',str(path),'-vn','-ar','44100','-ac','2','-c:a','libvorbis','-q:a','3','-f','ogg',str(target)],capture_output=True,text=True)
        if result.returncode:raise RuntimeError('Audio conversion failed for '+path.name+': '+result.stderr[-1000:])
    return path,target.read_bytes()


def firebase_config(path):
    if path is None:return {}
    data=json.loads(Path(path).read_text(encoding='utf-8'))
    if not isinstance(data,dict) or set(data)-{'apiKey','projectId'}:raise ValueError('Use only the public Firebase apiKey and projectId; never service-account credentials')
    if not all(isinstance(data.get(k),str) and data[k] for k in ('apiKey','projectId')):raise ValueError('Firebase configuration requires apiKey and projectId')
    return data


def build(output,*,dev=False,playtest=False,scene='forest',firebase=None,root=ROOT,runtime=RUNTIME,all_fonts=False):
    if dev and playtest:raise ValueError('Choose developer or playtester mode')
    root=Path(root).resolve();output=Path(output).resolve()
    if output.suffix.lower()!='.html':raise ValueError('The output must be an .html file')
    ffmpeg=shutil.which('ffmpeg')
    if not ffmpeg:raise RuntimeError('FFmpeg is required to encode browser-compatible audio')
    files={}
    for directory in ('engine','editor','compiler'):
        for path in (ROOT/directory).rglob('*.py'):
            if '__pycache__' not in path.parts:files[path.relative_to(ROOT).as_posix()]=path.read_bytes()
    for path in (root/'content').rglob('*'):
        if path.is_file() and not any(part.startswith('.') for part in path.relative_to(root).parts):
            if 'audio' not in path.relative_to(root/'content').parts:files[path.relative_to(root).as_posix()]=path.read_bytes()
    # The source-only GUI dependencies run against Pygbag's bundled pygame-ce.
    for package in (('pygame_gui','i18n') if dev else ()):
        spec=importlib.util.find_spec(package)
        if spec is None:raise RuntimeError('Install the editor dependencies before exporting: '+package)
        directory=Path(next(iter(spec.submodule_search_locations)))
        for path in directory.rglob('*'):
            if path.is_file() and '__pycache__' not in path.parts and path.suffix not in ('.pyc','.pyd','.so'):
                if not all_fonts and path.name.startswith(('NotoSansJP-','NotoSansSC-')):continue
                files[package+'/'+path.relative_to(directory).as_posix()]=path.read_bytes()
    audio=sorted(path for path in (root/'content/audio').rglob('*') if path.is_file() and path.suffix.lower() in ('.wav','.mp3','.ogg','.flac'))
    cache=ROOT/'.cache/web-audio'
    print('Encoding '+str(len(audio))+' browser audio files…',flush=True)
    with ThreadPoolExecutor(max_workers=4) as pool:
        for path,raw in pool.map(lambda p:_audio(p,cache,ffmpeg),audio):files[path.relative_to(root).as_posix()]=raw
    if dev:
        from importlib.metadata import distribution
        for package in ('pygame_gui','python-i18n'):
            dist=distribution(package)
            for file in dist.files or ():
                if file.name.upper().startswith(('LICENSE','LICENCE','COPYING','OFL')):
                    path=dist.locate_file(file)
                    if path.is_file():files['third_party/'+package+'/'+file.name]=path.read_bytes()
    for name in ('LICENSE',):
        if (ROOT/name).is_file():files[name]=(ROOT/name).read_bytes()
    baseline={name:hashlib.sha256(raw).hexdigest() for name,raw in files.items() if name.endswith('.timecat')}
    build_id=hashlib.sha256(json.dumps(baseline,sort_keys=True).encode()).hexdigest()[:16]
    config={'version':1,'buildId':build_id,'projectId':json.loads(files['content/project.timecat']).get('id','timecat'),
            'mode':'dev' if dev else 'playtest' if playtest else 'demo','dev':dev,'scene':scene,'firebase':firebase_config(firebase)}
    files['web-build.json']=json.dumps(config).encode();files['web-baseline.json']=json.dumps(baseline).encode()
    archive=io.BytesIO()
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as packed:
        for name,raw in sorted(files.items()):packed.writestr(name,raw)
    template=(ROOT/'compiler/web/shell.html').read_text(encoding='utf-8')
    label='TimeCat · Developer Preview' if dev else 'TimeCat · Browser Playtest Demo' if playtest else 'TimeCat · Browser Demo'
    substitutions={'TITLE':label,'LABEL':label,'DESCRIPTION':
        'Edit the campaign with the integrated world and node editor. Download your level changes to bring them back into the desktop project.' if dev else
        'A browser demo of TimeCat. For the full experience, play the store version. This demo has no community levels or Workshop features, and browser performance and audio may differ from the desktop game.',
        'TELEMETRY_STATUS':'No server is configured; diagnostics stay on this device.' if not config['firebase'] else 'Diagnostics are uploaded only if you opt in.',
        'RUNTIME_NOTICE':'The game and its assets are embedded in this file. The browser runtime loads from the Pygbag CDN, so the first launch needs an internet connection.',
        'CONFIG':json.dumps(config).replace('<','\\u003c'),'HOST':(ROOT/'compiler/web/host.js').read_text(encoding='utf-8'),
        'PAYLOAD':base64.b64encode(archive.getvalue()).decode(),'RUNTIME':runtime}
    import re
    html=re.sub(r'@@([A-Z_]+)@@',lambda match:substitutions[match[1]],template)
    output.parent.mkdir(parents=True,exist_ok=True);output.write_text(html,encoding='utf-8')
    print(str(output)+' ('+str(round(output.stat().st_size/1024/1024,1))+' MB)',flush=True)
    return output


def main(arguments=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=ROOT/'dist/TimeCat.html')
    modes=parser.add_mutually_exclusive_group();modes.add_argument('--dev',action='store_true');modes.add_argument('--playtest',action='store_true')
    parser.add_argument('--project',type=Path,default=ROOT);parser.add_argument('--all-fonts',action='store_true');parser.add_argument('--scene',default='forest');parser.add_argument('--firebase-config',type=Path)
    options=parser.parse_args(arguments)
    build(options.output,dev=options.dev,playtest=options.playtest,scene=options.scene,firebase=options.firebase_config,root=options.project,all_fonts=options.all_fonts)


if __name__=='__main__':main()
