"""Local level workshop: edit Python builders with backups and launch playtests.

Run python level_editor.py or edit_levels.cmd. The editor uses localhost only.
"""

import argparse
import subprocess
import sys
from urllib.parse import urlsplit, parse_qs
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None, ""):
    sys.path.insert(0, str(PROJECT_ROOT))
from editor.level_source import save_source, revision
from editor.entity_catalog import catalog
from tools.svg_shapes import compile_svg
import json
import os
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from editor.level_data import DATA_PATH, read_document, validate_document

HTML_PATH = Path(__file__).with_name("index.html")


class EditorHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def reply(self, status, payload, content_type="application/json"):
        data = (
            payload if isinstance(payload,bytes) else payload.encode("utf-8")
            if isinstance(payload, str)
            else json.dumps(payload).encode("utf-8")
        )
        self.send_response(status)
        self.send_header("Content-Type", content_type + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        try:self.wfile.write(data)
        except (ConnectionResetError,ConnectionAbortedError,BrokenPipeError):pass

    def do_GET(self):
        if urlsplit(self.path).path in ('/api/project','/api/level','/api/meta','/api/revision','/api/nodes'):
            from content.files import WRITE_LOCK
            with WRITE_LOCK:return self._get()
        return self._get()

    def _get(self):
        try:
            if self.path in ("/", "/level_editor.html"):
                self.reply(200, HTML_PATH.read_text(encoding="utf-8"), "text/html")
            elif urlsplit(self.path).path=='/api/docs':
                from editor import documentation
                query=parse_qs(urlsplit(self.path).query)
                self.reply(200,documentation.page(query['path'][0]) if 'path' in query else {'pages':documentation.search(query.get('q',[''])[0])})
            elif urlsplit(self.path).path.startswith('/docs-assets/'):
                from editor.documentation import ROOT
                from urllib.parse import unquote
                import mimetypes
                asset=(ROOT/unquote(urlsplit(self.path).path[len('/docs-assets/'):])).resolve()
                if not asset.is_relative_to(ROOT.resolve()) or asset.suffix.lower() not in ('.svg','.png','.jpg','.jpeg','.gif','.webp'):return self.reply(404,{'error':'Not found'})
                self.reply(200,asset.read_bytes(),mimetypes.guess_type(str(asset))[0] or 'application/octet-stream')
            elif self.path.startswith("/api/nodes?"):
                from editor.node_api import load
                query=parse_qs(urlsplit(self.path).query)
                self.reply(200,load(self.server,query.get("kind",["level"])[0],query["id"][0]))
            elif self.path == "/api/revision":
                self.reply(200, {"revision": revision(self.server.data_path)})
            elif self.path == "/api/level":
                self.reply(200, read_document(self.server.data_path))
            elif self.path=='/api/project':
                self.reply(200,{'document':read_document(self.server.data_path),'revision':revision(self.server.data_path),'catalog':catalog(),'source':str(self.server.data_path)})
            elif self.path.startswith("/api/art?"):
                from editor.python_artwork import preview
                from entities import Rat, Player

                name = parse_qs(urlsplit(self.path).query).get("name", ["wake"])[0]
                if name in self.server.pending_art:
                    result = self.server.pending_art[name]
                    self.reply(
                        200, {"aspect": result["aspect"], "shapes": result["shapes"]}
                    )
                elif getattr(__import__("entities"),name,None) is not None and getattr(getattr(__import__("entities"),name),"_editor_art",False):
                    from types import SimpleNamespace
                    from editor.python_artwork import DrawingPreview
                    drawing=getattr(__import__("entities"),name)
                    aspect=getattr(drawing,"_editor_aspect",1)
                    canvas=DrawingPreview(aspect)
                    drawing.draw(SimpleNamespace(x=0,y=0,width=aspect,height=1,art_width=aspect,art_height=1),None,canvas)
                    self.reply(200,{"aspect":aspect,"shapes":canvas.shapes})
                elif name in {**Rat.frame_counts, **Player.frame_counts}:
                    self.reply(200, preview(name, 0 if name == "sleep" else 1))
                else:
                    from editor.art_library import preview as asset_preview
                    try:
                        self.reply(200, asset_preview(name, int(parse_qs(urlsplit(self.path).query).get("frame", ["0"])[0]), self.server.library_path))
                    except ValueError:
                        self.reply(404, {"error": "Unknown Python artwork"})
            elif self.path == "/api/meta":
                self.reply(
                    200,
                    {
                        "source": str(self.server.data_path),
                        "revision": revision(self.server.data_path),
                        "catalog": catalog(),
                    },
                )
            elif self.path == "/api/playtest":
                self.reply(
                    200,
                    {
                        "running": self.server.playtest is not None
                        and self.server.playtest.poll() is None
                    },
                )
            elif self.path.startswith("/editor/"):
                relative = urlsplit(self.path).path.removeprefix("/editor/")
                path = (HTML_PATH.parent / "web" / relative).resolve()
                if not path.is_relative_to(
                    (HTML_PATH.parent / "web").resolve()
                ) or path.suffix not in (".js", ".css"):
                    return self.reply(404, {"error": "Not found"})
                self.reply(
                    200,
                    path.read_text(encoding="utf-8"),
                    "text/javascript" if path.suffix == ".js" else "text/css",
                )
            else:
                self.reply(404, {"error": "Not found"})
        except (OSError, ValueError, KeyError, TypeError) as error:
            self.reply(500, {"error": str(error)})

    def do_PUT(self):
        from content.files import WRITE_LOCK
        with WRITE_LOCK:return self._put()

    def _put(self):
        if self.path not in ("/api/level","/api/nodes"):
            return self.reply(404, {"error": "Not found"})
        expected = "http://" + self.headers.get("Host", "")
        if (
            self.headers.get("Origin", expected) != expected
            or self.headers.get_content_type() != "application/json"
        ):
            return self.reply(403, {"error": "Save from this editor using JSON."})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 8_000_000:
                raise ValueError("Level data must be smaller than 8 MB.")
            payload=json.loads(self.rfile.read(length))
            if self.path=="/api/nodes":
                from editor.node_api import save
                return self.reply(200,save(self.server,payload))
            document = validate_document(payload)
            path = Path(self.server.data_path)
            expected = self.headers.get("If-Match")
            if expected and revision(path) != expected:
                raise FileExistsError(
                    "The Python level file changed. Reload before saving."
                )
            from editor.python_artwork import save_artwork

            referenced = {
                item.get(key)
                for level in document["levels"]
                for item in level["objects"]
                for key in ("artwork","artwork_past","artwork_present")
            }
            pending = {
                name: result
                for name, result in self.server.pending_art.items()
                if name in referenced
            }
            from editor.python_artwork import replace_class_artwork
            replacements={name:result for name,result in pending.items() if result.get("replace_class")}
            replace_class_artwork(replacements,self.server.art_path)
            save_artwork({name:result for name,result in pending.items() if name not in replacements}, self.server.art_path)
            for section in document["levels"]:
                for item in section["objects"]:
                    for key in ("artwork","artwork_past","artwork_present"):
                        if item.get(key) in replacements:del item[key]
            from editor.art_library import promote
            selected_assets = {item.get("entity_class") for level in document["levels"] for item in level["objects"] if item.get("type") == "actor"}
            promoted = promote(selected_assets, self.server.art_path, self.server.library_path)
            updated = save_source(path, document, self.headers.get("If-Match"))
            self.reply(200, {"saved": True, "revision": updated, "source": str(path), "document":document})
        except FileExistsError as error:
            self.reply(409, {"error": str(error)})
        except (ValueError, TypeError, KeyError, OSError, SyntaxError) as error:
            self.reply(400, {"error": str(error)})

    def do_POST(self):
        expected = "http://" + self.headers.get("Host", "")
        if (
            self.headers.get("Origin", expected) != expected
            or self.headers.get_content_type() != "application/json"
        ):
            return self.reply(403, {"error": "Use this local editor."})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 4_000_000:
                raise ValueError("Request is too large.")
            data = json.loads(self.rfile.read(length))
            if self.path=="/api/node-entity":
                from editor.node_api import create
                return self.reply(200,create(self.server,data))
            if self.path == "/api/playtest" and data.get("action") == "stop":
                process = self.server.playtest
                if process is not None and process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=2)
                    except subprocess.TimeoutExpired:
                        process.kill()
                self.server.playtest = None
                return self.reply(200, {"stopped": True})
            if self.path == "/api/object-art":
                from editor.object_art import capture_object
                return self.reply(200,capture_object(self.server.renderer,data,self.server.pending_art))
            if self.path == "/api/edit-art":
                from editor.object_art import compile_art
                result=compile_art(data)
                self.server.pending_art[result["name"]]=result
                return self.reply(200,result)
            if self.path == "/api/render":
                return self.reply(200, self.server.renderer.render(data,self.server.pending_art))
            if self.path == "/api/svg":
                from tools.convert_svg import convert
                import uuid

                name = "draw_imported_" + uuid.uuid4().hex[:12]
                result = convert(data["svg"], name)
                self.server.pending_art[name] = result
                return self.reply(200, result)
            if self.path != "/api/playtest":
                return self.reply(404, {"error": "Not found"})
            document = read_document(self.server.data_path)
            level = next(
                (
                    level
                    for level in document["levels"]
                    if level["id"] == data.get("level")
                ),
                None,
            )
            if level is None:
                raise ValueError("Unknown playtest level.")
            timeline = data.get("timeline", "moss")
            if timeline not in ("lab", "moss"):
                raise ValueError("Choose one timeline for playtesting.")
            mode = data.get("mode", "preview")
            if mode not in ("native", "preview", "terminal"):
                raise ValueError("Unknown playtest renderer.")
            env = os.environ.copy()
            if Path(self.server.data_path).is_dir() and any(Path(self.server.data_path).glob("*.timecat")):
                env["TIMECAT_PROJECT_ROOT"]=str(Path(self.server.data_path).parent)
            env["ASCIICAT_EDITOR_LEVEL"] = level["id"]
            env["ASCIICAT_EDITOR_TIMELINE"] = timeline
            env["ASCIICAT_LEVEL_SOURCE"] = str(self.server.data_path)
            env["ASCIICAT_ART_SOURCE"] = str(self.server.art_path)
            spawn = data.get("spawn")
            if spawn is not None and (
                not isinstance(spawn, list)
                or len(spawn) != 2
                or any(not isinstance(value, (int, float)) for value in spawn)
            ):
                raise ValueError("Invalid spawn point.")
            env["ASCIICAT_EDITOR_SPAWN"] = json.dumps(spawn)
            interpreter = PROJECT_ROOT / ".venv-preview" / "Scripts" / "python.exe"
            command = [
                str(interpreter) if interpreter.exists() else sys.executable,
                str(PROJECT_ROOT / "main.py"),
                "--scene",
                "forest" if level.get("scene") == "origin" else "dungeon",
            ]
            command.append("--terminal" if mode=="terminal" else "--pygame")
            flags = (
                (
                    subprocess.CREATE_NEW_CONSOLE
                    if mode == "terminal"
                    else subprocess.CREATE_NO_WINDOW
                )
                if os.name == "nt"
                else 0
            )
            previous = self.server.playtest
            if previous is not None and previous.poll() is None:
                previous.terminate()
                try:
                    previous.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    previous.kill()
            self.server.playtest = subprocess.Popen(
                command, cwd=PROJECT_ROOT, env=env, creationflags=flags
            )
            self.reply(200, {"launched": True, "pid": self.server.playtest.pid})
        except (ValueError, KeyError, OSError, TypeError) as error:
            self.reply(400, {"error": str(error)})


def make_server(port=8765, data_path=DATA_PATH):
    server = ThreadingHTTPServer(("127.0.0.1", port), EditorHandler)
    server.data_path = Path(data_path)
    server.playtest = None
    from editor.rendering import EditorRenderer
    server.renderer = EditorRenderer()
    server.pending_art = {}
    server.art_path = (
        PROJECT_ROOT / "entities"
        if Path(data_path).resolve() == DATA_PATH.resolve()
        else Path(data_path).parent / "entities"
    )
    if not server.art_path.exists():
        import shutil

        shutil.copytree(PROJECT_ROOT / "entities", server.art_path, dirs_exist_ok=True)
    server.library_path = PROJECT_ROOT / "unused_entities.py" if Path(data_path).resolve() == DATA_PATH.resolve() else server.art_path.parent / "unused_entities.py"
    if not server.library_path.exists() and (PROJECT_ROOT / "unused_entities.py").exists():
        import shutil
        shutil.copy2(PROJECT_ROOT / "unused_entities.py", server.library_path)
    return server


def main():
    import threading

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument(
        "--no-browser", action="store_true", help="Serve only, without a window."
    )
    parser.add_argument(
        "--browser",
        action="store_true",
        help="Use a browser tab instead of the desktop window.",
    )
    options = parser.parse_args()
    data_path=DATA_PATH
    if not data_path.exists():
        from content.projects import release_project,activate
        root=release_project()
        if root:activate(root);data_path=root/"levels"
    with make_server(options.port,data_path) as server:
        url = f"http://127.0.0.1:{server.server_port}"
        if sys.stdout is not None:
            print("ASCIICat level editor: " + url, flush=True)
        if options.no_browser or options.browser:
            if options.browser:
                webbrowser.open(url)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
        else:
            from editor.window import run_window

            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                run_window(url)
            finally:
                server.shutdown()
                thread.join(timeout=3)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        if os.name == "nt" and sys.stdout is None:
            import ctypes

            ctypes.windll.user32.MessageBoxW(
                None, str(error), "ASCIICat level editor", 0x10
            )
        else:
            raise
