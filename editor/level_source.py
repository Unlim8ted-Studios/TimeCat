"""JSON level storage, plus legacy Python import/export compatibility."""

import ast
import hashlib
import json
import os
from pathlib import Path
import pprint
import shutil
import tempfile
from datetime import datetime


def assignment(text):
    tree = ast.parse(text)
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "LEVEL_DOCUMENT"
            for target in node.targets
        ):
            return node.value
    raise ValueError("Expected a LEVEL_DOCUMENT literal assignment.")


def builder_document(text):
    tree = ast.parse(text)
    levels = []
    for function in tree.body:
        if not isinstance(function, ast.FunctionDef) or not function.name.startswith(
            "build_"
        ):
            continue
        level = None
        for statement in function.body:
            if (
                isinstance(statement, ast.Expr)
                and isinstance(statement.value, ast.Constant)
                and isinstance(statement.value.value, str)
            ):
                continue
            if not isinstance(statement, ast.Expr) or not isinstance(
                statement.value, ast.Call
            ):
                raise ValueError(
                    "Level builders must use literal level.configure/object calls."
                )
            call = statement.value
            if (
                not isinstance(call.func, ast.Attribute)
                or not isinstance(call.func.value, ast.Name)
                or call.func.value.id != "level"
            ):
                raise ValueError("Unknown level builder command.")
            values = {
                keyword.arg: ast.literal_eval(keyword.value)
                for keyword in call.keywords
            }
            if call.func.attr == "configure":
                level = values
                level["objects"] = []
                levels.append(level)
            else:
                if level is None:
                    raise ValueError("Configure a level before adding objects.")
                if len(call.args) != 1:
                    raise ValueError("Objects need one literal ID.")
                level["objects"].append(
                    dict(
                        id=ast.literal_eval(call.args[0]), type=call.func.attr, **values
                    )
                )
    if not levels:
        raise ValueError("No Python level builders found.")
    return {"version": 1, "levels": levels}


def call_source(method, identifier, values, indent=4):
    prefix = " " * indent + "level." + method + "("
    entries = ([repr(identifier)] if identifier is not None else []) + [
        key + "=" + pprint.pformat(value, width=88, sort_dicts=False)
        for key, value in values.items()
    ]
    single = prefix + ", ".join(entries) + ")"
    if len(single) < 110 and "\n" not in single:
        return single
    return (
        prefix
        + "\n"
        + ",\n".join(
            " " * (indent + 4) + entry.replace("\n", "\n" + " " * (indent + 4))
            for entry in entries
        )
        + ",\n"
        + " " * indent
        + ")"
    )


def generate_builders(document):
    text = '"""Level builders. Geometry and circuits are ordinary Python calls.\n\nEdited by the level workshop; story logic stays in its own scripts.\n"""\n'
    for level in document["levels"]:
        text += "\n\ndef build_" + level["id"] + "(level):\n"
        text += (
            call_source(
                "configure",
                None,
                {key: value for key, value in level.items() if key != "objects"},
            )
            + "\n"
        )
        for item in level["objects"]:
            text += (
                call_source(
                    item["type"],
                    item["id"],
                    {
                        key: value
                        for key, value in item.items()
                        if key not in ("type", "id")
                    },
                )
                + "\n"
            )
    return text


def update_builders(text, document):
    tree = ast.parse(text)
    lines = text.splitlines(keepends=True)
    offsets = [0]
    for line in lines:
        offsets.append(offsets[-1] + len(line))

    def span(node):
        return (
            offsets[node.lineno - 1]
            + len(lines[node.lineno - 1].encode()[: node.col_offset].decode()),
            offsets[node.end_lineno - 1]
            + len(lines[node.end_lineno - 1].encode()[: node.end_col_offset].decode()),
        )

    edits = []
    seen = set()
    by_id = {level["id"]: level for level in document["levels"]}
    for function in tree.body:
        if not isinstance(function, ast.FunctionDef) or not function.name.startswith(
            "build_"
        ):
            continue
        level_id = function.name[6:]
        if level_id not in by_id:
            edits.append(
                (offsets[function.lineno - 1], offsets[function.end_lineno], "")
            )
            continue
        data = by_id[level_id]
        seen.add(level_id)
        records = {item["id"]: item for item in data["objects"]}
        found = set()
        for statement in function.body:
            if not isinstance(statement, ast.Expr) or not isinstance(
                statement.value, ast.Call
            ):
                continue
            call = statement.value
            method = call.func.attr
            if method == "configure":
                new = {key: value for key, value in data.items() if key != "objects"}
                identifier = None
            else:
                identifier = ast.literal_eval(call.args[0])
                found.add(identifier)
                if identifier not in records:
                    edits.append(
                        (
                            offsets[statement.lineno - 1],
                            offsets[statement.end_lineno],
                            "",
                        )
                    )
                    continue
                record = records[identifier]
                new = {
                    key: value
                    for key, value in record.items()
                    if key not in ("id", "type")
                }
                if record["type"] != method:
                    start, end = span(call)
                    edits.append(
                        (
                            start,
                            end,
                            call_source(record["type"], identifier, new).lstrip(),
                        )
                    )
                    continue
            old = {keyword.arg: keyword for keyword in call.keywords}
            if set(old) == set(new):
                for key, value in new.items():
                    if ast.literal_eval(old[key].value) != value:
                        start, end = span(old[key].value)
                        rendered = pprint.pformat(
                            value, width=100, sort_dicts=False
                        ).replace("\n", "\n" + " " * old[key].value.col_offset)
                        if isinstance(value, str) and text[start : start + 1] == '"':
                            rendered = json.dumps(value, ensure_ascii=False)
                        edits.append((start, end, rendered))
            else:
                start, end = span(call)
                edits.append(
                    (start, end, call_source(method, identifier, new).lstrip())
                )
        added = [item for item in data["objects"] if item["id"] not in found]
        if added:
            addition = "".join(
                call_source(
                    item["type"],
                    item["id"],
                    {
                        key: value
                        for key, value in item.items()
                        if key not in ("id", "type")
                    },
                )
                + "\n"
                for item in added
            )
            end = offsets[function.end_lineno]
            edits.append((end, end, addition))
    for start, end, replacement in sorted(edits, reverse=True):
        text = text[:start] + replacement + text[end:]
    for level in document["levels"]:
        if level["id"] not in seen:
            fragment = generate_builders({"levels": [level]})
            text += "\n\n" + fragment[fragment.index("def build_") :]
    if builder_document(text) != document:
        raise ValueError("Edited Python builders did not round-trip correctly.")
    return text



def level_files(path):
    import re
    path=Path(path)
    if any(path.glob("level*.timecat")):
        from engine.content.levels import level_files as json_files
        return json_files(path)
    return sorted((file for file in path.glob('level*.py') if re.fullmatch(r'level\d+\.py',file.name)),key=lambda file:int(re.search(r'\d+',file.stem).group()))


def source_owners(path):
    result={}
    for file in level_files(path):
        if file.suffix == ".timecat":
            from engine.content.files import read
            result[read(file)["level"]["id"]] = file
            continue
        text=file.read_text(encoding='utf-8')
        try:document=builder_document(text)
        except ValueError as error:
            if str(error)=='No Python level builders found.':continue
            raise
        for level in document['levels']:result[level['id']]=file
    return result


def read_repository(path):
    if any(Path(path).glob("level*.timecat")):
        from engine.content.levels import read_document
        return read_document(path)
    levels=[]
    for file in level_files(path):
        try:document=builder_document(file.read_text(encoding='utf-8'))
        except ValueError as error:
            if str(error)=='No Python level builders found.':continue
            raise
        levels.extend(document['levels'])
    levels.sort(key=lambda section: section.get('scene') == 'origin')
    return {'version':1,'levels':levels}


def save_repository(path,document,expected_revision=None):
    path=Path(path)
    if expected_revision and revision(path)!=expected_revision:raise FileExistsError('A level file changed outside the editor. Reload before saving.')
    if any(path.glob("level*.timecat")):
        from engine.content.levels import save_document
        save_document(path,document)
        return revision(path)
    owners=source_owners(path)
    next_number=max((int(file.stem[5:]) for file in level_files(path)),default=0)+1
    plans=[]
    for data in document['levels']:
        file=owners.get(data['id'])
        subset={'version':1,'levels':[data]}
        if file is None:
            file=path/('level'+str(next_number)+'.py');next_number+=1
            text='"""'+data['name'].replace('"','')+'"""\nfrom editor.level_data import load_level\nfrom engine.mechanics import PuzzleLevel\n\ndef build(scene, document):\n    data,_ = load_level(scene.puzzles, document, '+repr(data['id'])+')\n    return PuzzleLevel(data["name"],data["left"],data["right"],data["floor"],tuple(data["checkpoint"]),data.get("exit_timeline","moss"))\n\n'
            generated=generate_builders(subset);text+=generated[generated.index('def build_'):]
            plans.append((file,text,None))
        else:
            old=file.read_text(encoding='utf-8');text=update_source(old,subset)
            if text!=old:plans.append((file,text,old))
    # Validate every planned source before changing any file.
    for file,text,old in plans:ast.parse(text)
    committed=[]
    try:
        for file,text,old in plans:
            if old is not None:
                backups=path/'.backups';backups.mkdir(exist_ok=True)
                shutil.copy2(file,backups/(file.stem+'.'+datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.py'))
                shutil.copy2(file,file.with_suffix('.py.bak'))
            descriptor,temporary=tempfile.mkstemp(prefix='.level-',suffix='.tmp',dir=path)
            try:
                with os.fdopen(descriptor,'w',encoding='utf-8') as stream:stream.write(text)
                os.replace(temporary,file)
            finally:
                if os.path.exists(temporary):os.unlink(temporary)
            committed.append((file,old))
    except Exception:
        for file,old in reversed(committed):
            if old is None:file.unlink(missing_ok=True)
            else:file.write_text(old,encoding='utf-8')
        raise
    return revision(path)

def read_source(path):
    if Path(path).is_dir():return read_repository(path)
    text = Path(path).read_text(encoding="utf-8")
    if text.lstrip().startswith("{"):
        data = json.loads(text)
        if data.get("format") == "timecat" and data.get("kind") == "level":
            from engine.content.levels import apply_circuits
            return {"version":1,"levels":[apply_circuits(data)]}
        return data
    if "LEVEL_DOCUMENT" not in text:
        return builder_document(text)
    return ast.literal_eval(assignment(text))


def revision(path):
    path=Path(path)
    content=b''.join(file.name.encode()+b'\0'+file.read_bytes() for file in level_files(path)) if path.is_dir() else path.read_bytes()
    return hashlib.sha256(content).hexdigest()


def update_source(text, document):
    if text.lstrip().startswith("{"):
        return json.dumps(document, indent=2) + "\n"
    if "LEVEL_DOCUMENT" not in text:
        return update_builders(text, document)
    node = assignment(text)
    lines = text.splitlines(keepends=True)
    offsets = [0]
    for line in lines:
        offsets.append(offsets[-1] + len(line))

    def span(node):
        # AST columns count UTF-8 bytes; convert them before slicing text.
        start = offsets[node.lineno - 1] + len(
            lines[node.lineno - 1].encode()[: node.col_offset].decode()
        )
        end = offsets[node.end_lineno - 1] + len(
            lines[node.end_lineno - 1].encode()[: node.end_col_offset].decode()
        )
        return start, end

    edits = []

    def patch(node, value):
        old = ast.literal_eval(node)
        if old == value:
            return
        if (
            isinstance(node, ast.Dict)
            and isinstance(value, dict)
            and list(old) == list(value)
        ):
            for key, child in zip(node.keys, node.values):
                patch(child, value[ast.literal_eval(key)])
            return
        if (
            isinstance(node, (ast.List, ast.Tuple))
            and isinstance(value, (list, tuple))
            and len(old) == len(value)
        ):
            if not all(isinstance(item, dict) and "id" in item for item in old) or [
                item["id"] for item in old
            ] == [item["id"] for item in value]:
                for child, item in zip(node.elts, value):
                    patch(child, item)
                return
        start, end = span(node)
        replacement = pprint.pformat(value, width=100, sort_dicts=False, indent=4)
        indent = " " * node.col_offset
        replacement = replacement.replace("\n", "\n" + indent)
        edits.append((start, end, replacement))

    patch(node, document)
    for start, end, replacement in sorted(edits, reverse=True):
        text = text[:start] + replacement + text[end:]
    if ast.literal_eval(assignment(text)) != document:
        raise ValueError("Python source validation failed.")
    return text


def save_source(path, document, expected_revision=None):
    path = Path(path)
    if path.is_dir():return save_repository(path,document,expected_revision)
    if expected_revision and revision(path) != expected_revision:
        raise FileExistsError(
            "The Python file changed outside the editor. Reload before saving."
        )
    text = update_source(path.read_text(encoding="utf-8"), document)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    backups = path.parent / ".backups"
    backups.mkdir(exist_ok=True)
    shutil.copy2(path, backups / (path.stem + "." + stamp + path.suffix))
    shutil.copy2(path, path.with_suffix(path.suffix + ".bak"))
    descriptor, temporary = tempfile.mkstemp(
        prefix=".level-", suffix=".tmp", dir=path.parent
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as stream:
            stream.write(text)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return revision(path)
