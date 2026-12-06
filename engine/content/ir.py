"""Lossless syntax nodes for migrating existing behavior without Python strings.

The migrated graph is a structured, connected Python syntax tree. It is editable
as node groups and compiles back to ordinary engine-compatible implementations.
New interaction graphs use the smaller typed operations in engine.content.graph.
"""
import ast
import base64
import copy


def pack_literal(value):
    if isinstance(value, tuple): return {"$tuple": [pack_literal(v) for v in value]}
    if isinstance(value, set): return {"$set": [pack_literal(v) for v in value]}
    if isinstance(value, dict): return {"$dict": [[pack_literal(k), pack_literal(v)] for k, v in value.items()]}
    if isinstance(value, list): return [pack_literal(v) for v in value]
    if isinstance(value, bytes): return {"$bytes": base64.b64encode(value).decode("ascii")}
    if isinstance(value, complex): return {"$complex": [value.real, value.imag]}
    if value is Ellipsis: return {"$ellipsis": True}
    return value


def unpack_literal(value):
    if isinstance(value, list): return [unpack_literal(v) for v in value]
    if isinstance(value, dict):
        if "$tuple" in value: return tuple(unpack_literal(v) for v in value["$tuple"])
        if "$set" in value: return set(unpack_literal(v) for v in value["$set"])
        if "$dict" in value: return {unpack_literal(k): unpack_literal(v) for k, v in value["$dict"]}
        if "$bytes" in value: return base64.b64decode(value["$bytes"], validate=True)
        if "$complex" in value: return complex(*value["$complex"])
        if "$ellipsis" in value: return Ellipsis
    return value


def socket_type(node):
    if isinstance(node, ast.stmt): return "execution"
    if isinstance(node, (ast.Compare, ast.BoolOp)): return "boolean"
    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool): return "boolean"
        if isinstance(node.value, (int, float)): return "number"
        if isinstance(node.value, str): return "string"
    if isinstance(node, ast.BinOp): return "number"
    if isinstance(node, ast.Attribute):
        if node.attr in ("pressed", "enabled", "dead", "grounded", "powered", "eaten"): return "boolean"
        if node.attr in ("x", "y", "width", "height", "velocity_x", "velocity_y", "time", "health"): return "number"
        if "color" in node.attr: return "color"
    return "any"


def category(node):
    if isinstance(node, (ast.If, ast.For, ast.While, ast.Break, ast.Continue)): return "Control flow"
    if isinstance(node, (ast.BinOp, ast.UnaryOp)): return "Mathematics"
    if isinstance(node, (ast.BoolOp, ast.Compare)): return "Logic"
    if isinstance(node, (ast.Assign, ast.AugAssign, ast.Name, ast.Attribute)): return "Variables"
    if isinstance(node, (ast.FunctionDef, ast.arguments, ast.arg, ast.Return)): return "Functions"
    if isinstance(node, ast.ClassDef): return "Entities"
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
        if node.func.attr in ("polygon", "path", "line", "circle", "ellipse", "rectangle", "pixel", "local"): return "Drawing"
        if node.func.attr in ("play", "music", "stop"): return "Audio"
        if node.func.attr in ("move", "respawn", "push_boxes"): return "Physics"
    return "Values"


def encode(tree):
    nodes, groups = [], {}

    def visit(value, depth=0, scope=""):
        if isinstance(value, ast.AST):
            identifier = "n" + str(len(nodes))
            record = {"id": identifier, "op": "syntax." + type(value).__name__,
                      "category": category(value), "output_type": socket_type(value), "fields": {},
                      "editor": {"x": depth * 230, "y": len(nodes) * 48}}
            nodes.append(record)
            if isinstance(value, (ast.Constant, ast.List, ast.Tuple, ast.Set, ast.Dict)):
                try:
                    literal = ast.literal_eval(value)
                except (ValueError, TypeError):
                    pass
                else:
                    record["op"] = "literal"
                    record["value"] = pack_literal(literal)
                    record["fields"] = {}
                    return {"node": identifier}
            child_scope = scope
            if isinstance(value, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                child_scope = (scope + "." if scope else "") + value.name
                groups[child_scope] = identifier
            for name, field in ast.iter_fields(value):
                record["fields"][name] = visit(field, depth + 1, child_scope)
            return {"node": identifier}
        if isinstance(value, list): return [visit(item, depth, scope) for item in value]
        return pack_literal(value)

    root = visit(tree)
    return {"format": "timecat.syntax", "version": 1, "root": root["node"], "nodes": nodes, "groups": groups}


def decode(graph):
    if graph.get('format')=='timecat.program':
        from engine.content.program import decode as compile_program
        return compile_program(graph)
    if graph.get("format") != "timecat.syntax" or graph.get("version") != 1:
        raise ValueError("Unknown syntax graph format")
    records = {node["id"]: node for node in graph["nodes"]}
    if len(records) != len(graph["nodes"]): raise ValueError("Duplicate syntax node IDs")
    visiting, done = set(), {}

    def visit(value):
        if isinstance(value, dict) and set(value) == {"node"}:
            identifier = value["node"]
            if identifier in visiting: raise ValueError("Cyclic syntax graph")
            if identifier in done: return copy.deepcopy(done[identifier])
            if identifier not in records: raise ValueError("Dangling syntax connection: " + identifier)
            record = records[identifier]
            visiting.add(identifier)
            if record["op"] == "literal":
                result = ast.parse(repr(unpack_literal(record["value"])), mode="eval").body
            else:
                name = record["op"].removeprefix("syntax.")
                cls = getattr(ast, name, None)
                if not isinstance(cls, type) or not issubclass(cls, ast.AST): raise ValueError("Unknown syntax node: " + name)
                result = cls(**{key: visit(item) for key, item in record["fields"].items()})
            visiting.remove(identifier)
            done[identifier] = result
            return copy.deepcopy(result)
        if isinstance(value, list): return [visit(item) for item in value]
        return unpack_literal(value)

    return ast.fix_missing_locations(visit({"node": graph["root"]}))


def source(graph):
    return ast.unparse(decode(graph)) + "\n"
