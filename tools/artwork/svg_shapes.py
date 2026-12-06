"""Convert SVG geometry into the game's primitive polygon/line commands."""

import math
import re
import xml.etree.ElementTree as ET

NUM = r"[-+]?(?:\d*\.\d+|\d+\.?\d*)(?:[eE][-+]?\d+)?"
IDENTITY = (1, 0, 0, 1, 0, 0)


def multiply(a, b):
    return (
        a[0] * b[0] + a[2] * b[1],
        a[1] * b[0] + a[3] * b[1],
        a[0] * b[2] + a[2] * b[3],
        a[1] * b[2] + a[3] * b[3],
        a[0] * b[4] + a[2] * b[5] + a[4],
        a[1] * b[4] + a[3] * b[5] + a[5],
    )


def transform(text):
    result = IDENTITY
    for name, raw in re.findall(r"(\w+)\(([^)]*)\)", text or ""):
        values = list(map(float, re.findall(NUM, raw)))
        if name == "matrix" and len(values) == 6:
            matrix = tuple(values)
        elif name == "translate":
            matrix = (1, 0, 0, 1, values[0], values[1] if len(values) > 1 else 0)
        elif name == "scale":
            matrix = (
                values[0],
                0,
                0,
                values[1] if len(values) > 1 else values[0],
                0,
                0,
            )
        elif name == "rotate":
            angle = math.radians(values[0])
            c, s = math.cos(angle), math.sin(angle)
            matrix = (c, s, -s, c, 0, 0)
            if len(values) == 3:
                matrix = multiply(
                    multiply((1, 0, 0, 1, values[1], values[2]), matrix),
                    (1, 0, 0, 1, -values[1], -values[2]),
                )
        elif name == "skewX":
            matrix = (1, 0, math.tan(math.radians(values[0])), 1, 0, 0)
        elif name == "skewY":
            matrix = (1, math.tan(math.radians(values[0])), 0, 1, 0, 0)
        else:
            continue
        result = multiply(result, matrix)
    return result


def color(text):
    if text in ("none", "transparent", None):
        return None
    names = {
        "white": "#ffffff",
        "black": "#000000",
        "red": "#ff0000",
        "green": "#008000",
        "blue": "#0000ff",
        "gray": "#808080",
        "grey": "#808080",
        "yellow": "#ffff00",
        "purple": "#800080",
    }
    text = names.get(text.lower(), text)
    if text.startswith("#"):
        value = text[1:]
        if len(value) == 3:
            value = "".join(c * 2 for c in value)
        if len(value) in (6, 8):
            return [int(value[i : i + 2], 16) for i in (0, 2, 4)]
    if text.startswith("rgb"):
        values = re.findall(NUM, text)
        if len(values) >= 3:
            return [max(0, min(255, round(float(v)))) for v in values[:3]]
    raise ValueError("Unsupported SVG paint: " + text)


def path_points(text):
    tokens = re.findall(r"[MmLlHhVvCcSsQqTtAaZz]|" + NUM, text)
    index = 0
    command = None
    point = (0.0, 0.0)
    start = point
    points = []
    paths = []
    control = None
    arity = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "T": 2, "A": 7}
    while index < len(tokens):
        if tokens[index].isalpha():
            command = tokens[index]
            index += 1
        if command is None:
            raise ValueError("Malformed SVG path.")
        kind = command.upper()
        relative = command.islower()
        if kind == "Z":
            points.append(start)
            paths.append((points, True))
            points = []
            point = start
            command = None
            control = None
            continue
        count = arity[kind]
        if index + count > len(tokens):
            raise ValueError("Incomplete SVG path.")
        values = list(map(float, tokens[index : index + count]))
        index += count

        def coord(x, y):
            return (x + point[0], y + point[1]) if relative else (x, y)

        old = point
        if kind == "M":
            if points:
                paths.append((points, False))
            point = coord(*values)
            start = point
            points = [point]
            command = "l" if relative else "L"
            control = None
            continue
        if not points:
            points = [point]
        if kind == "L":
            point = coord(*values)
            points.append(point)
        elif kind == "H":
            point = (point[0] + values[0] if relative else values[0], point[1])
            points.append(point)
        elif kind == "V":
            point = (point[0], point[1] + values[0] if relative else values[0])
            points.append(point)
        elif kind in ("C", "S", "Q", "T"):
            if kind == "C":
                first = coord(*values[:2])
                second = coord(*values[2:4])
                end = coord(*values[4:])
            elif kind == "S":
                first = (
                    (2 * point[0] - control[0], 2 * point[1] - control[1])
                    if control
                    else point
                )
                second = coord(*values[:2])
                end = coord(*values[2:])
            elif kind == "Q":
                first = coord(*values[:2])
                end = coord(*values[2:])
                second = None
            else:
                first = (
                    (2 * point[0] - control[0], 2 * point[1] - control[1])
                    if control
                    else point
                )
                end = coord(*values)
                second = None
            for step in range(1, 13):
                t = step / 12
                u = 1 - t
                points.append(
                    tuple(
                        (
                            u**3 * old[i]
                            + 3 * u * u * t * first[i]
                            + 3 * u * t * t * second[i]
                            + t**3 * end[i]
                            if second
                            else u * u * old[i] + 2 * u * t * first[i] + t * t * end[i]
                        )
                        for i in (0, 1)
                    )
                )
            point = end
            control = second or first
        elif kind == "A":
            rx, ry, angle, large, sweep, x, y = values
            end = coord(x, y)
            rx, ry = abs(rx), abs(ry)
            if rx == 0 or ry == 0 or point == end:
                points.append(end)
                point = end
                continue
            phi = math.radians(angle)
            c, s = math.cos(phi), math.sin(phi)
            dx, dy = (point[0] - end[0]) / 2, (point[1] - end[1]) / 2
            xp, yp = c * dx + s * dy, -s * dx + c * dy
            scale = max(1, math.sqrt(xp * xp / (rx * rx) + yp * yp / (ry * ry)))
            rx *= scale
            ry *= scale
            factor = math.sqrt(
                max(
                    0,
                    (rx * rx * ry * ry - rx * rx * yp * yp - ry * ry * xp * xp)
                    / max(1e-12, rx * rx * yp * yp + ry * ry * xp * xp),
                )
            ) * (-1 if bool(large) == bool(sweep) else 1)
            cxp, cyp = factor * rx * yp / ry, -factor * ry * xp / rx
            cx = c * cxp - s * cyp + (point[0] + end[0]) / 2
            cy = s * cxp + c * cyp + (point[1] + end[1]) / 2
            first = math.atan2((yp - cyp) / ry, (xp - cxp) / rx)
            last = math.atan2((-yp - cyp) / ry, (-xp - cxp) / rx)
            delta = (last - first) % (math.tau)
            if not sweep:
                delta -= math.tau
            for step in range(1, 17):
                a = first + delta * step / 16
                points.append(
                    (
                        cx + c * rx * math.cos(a) - s * ry * math.sin(a),
                        cy + s * rx * math.cos(a) + c * ry * math.sin(a),
                    )
                )
            point = end
        if kind not in ("C", "S", "Q", "T"):
            control = None
    if points:
        paths.append((points, False))
    return paths


def clip_polygon(points, boundary):
    """Clip a primitive polygon against a convex mask."""
    area = sum(
        a[0] * b[1] - a[1] * b[0] for a, b in zip(boundary, boundary[1:] + boundary[:1])
    )
    sign = 1 if area >= 0 else -1
    result = list(points)
    for first, last in zip(boundary, boundary[1:] + boundary[:1]):
        source = result
        result = []
        if not source:
            break

        def distance(point):
            return sign * (
                (last[0] - first[0]) * (point[1] - first[1])
                - (last[1] - first[1]) * (point[0] - first[0])
            )

        previous = source[-1]
        old = distance(previous)
        for point in source:
            current = distance(point)
            if (current >= 0) != (old >= 0):
                t = old / (old - current)
                result.append(
                    (
                        previous[0] + (point[0] - previous[0]) * t,
                        previous[1] + (point[1] - previous[1]) * t,
                    )
                )
            if current >= 0:
                result.append(point)
            previous, old = point, current
    return result


def compile_svg(text, compact=False):
    if (
        len(text) > 1_000_000
        or "<!DOCTYPE" in text.upper()
        or "<!ENTITY" in text.upper()
    ):
        raise ValueError("SVG is too large or contains an external definition.")
    try:
        root = ET.fromstring(text)
    except ET.ParseError as error:
        raise ValueError("Malformed SVG: " + str(error)) from error
    view = list(map(float, re.findall(NUM, root.get("viewBox", ""))))
    if len(view) != 4:
        view = [
            0,
            0,
            float(re.findall(NUM, root.get("width", "100"))[0]),
            float(re.findall(NUM, root.get("height", "100"))[0]),
        ]
    ox, oy, width, height = view
    if width <= 0 or height <= 0:
        raise ValueError("SVG needs a positive viewBox.")
    shapes = []
    warnings = set()
    gradients = {}
    gradient_axes = {}
    radial_gradients = {}
    for node in root.iter():
        if node.tag.split("}")[-1] not in ("linearGradient", "radialGradient"):
            continue
        stops = []
        for stop in node:
            if stop.tag.split("}")[-1] != "stop":
                continue
            props = dict(
                pair.split(":", 1)
                for pair in stop.get("style", "").split(";")
                if ":" in pair
            )
            offset = stop.get("offset", "0")
            position = float(offset.rstrip("%")) / (100 if "%" in offset else 1)
            stops.append(
                (
                    position,
                    color(stop.get("stop-color", props.get("stop-color", "#000000"))),
                )
            )
        if stops:
            gradients[node.get("id")] = sorted(stops)
            if node.tag.split("}")[-1] == "radialGradient":
                radial_gradients[node.get("id")] = (
                    node.get("cx", ".5"),
                    node.get("cy", ".5"),
                    node.get("r", ".5"),
                )
            gradient_axes[node.get("id")] = (
                node.get("x1", "0"),
                node.get("y1", "0"),
                node.get("x2", "1"),
                node.get("y2", "0"),
            )

    def paint(text):
        if text.startswith("url("):
            name = text.split("#", 1)[-1].split(")", 1)[0]
            if name not in gradients:
                raise ValueError("Unknown SVG gradient: " + name)
            return gradients[name][len(gradients[name]) // 2][1]
        return color(text)

    def clip_band(points, limit, above):
        out = []
        if not points:
            return out
        previous = points[-1]
        for point in points:
            inside = point[1] >= limit if above else point[1] <= limit
            prev_inside = previous[1] >= limit if above else previous[1] <= limit
            if inside != prev_inside:
                t = (limit - previous[1]) / (point[1] - previous[1])
                out.append((previous[0] + (point[0] - previous[0]) * t, limit))
            if inside:
                out.append(point)
            previous = point
        return out

    def gradient_fill(points, reference, alpha):
        name = reference.split("#", 1)[-1].split(")", 1)[0]
        stops = gradients[name]

        def unit(value):
            return float(value.rstrip("%")) / (100 if "%" in value else 1)

        x1, y1, x2, y2 = map(unit, gradient_axes[name])
        minx, maxx = min(x for x, y in points), max(x for x, y in points)
        miny, maxy = min(y for x, y in points), max(y for x, y in points)
        origin = (minx + (maxx - minx) * x1, miny + (maxy - miny) * y1)
        vx, vy = (maxx - minx) * (x2 - x1), (maxy - miny) * (y2 - y1)
        length = max(0.000001, vx * vx + vy * vy)

        def projection(point):
            return ((point[0] - origin[0]) * vx + (point[1] - origin[1]) * vy) / length

        def clip(points, limit, above):
            result = []
            if not points:
                return result
            previous = points[-1]
            previous_value = projection(previous)
            for point in points:
                value = projection(point)
                inside = value >= limit if above else value <= limit
                before = previous_value >= limit if above else previous_value <= limit
                if inside != before:
                    t = (limit - previous_value) / (value - previous_value)
                    result.append(
                        (
                            previous[0] + (point[0] - previous[0]) * t,
                            previous[1] + (point[1] - previous[1]) * t,
                        )
                    )
                if inside:
                    result.append(point)
                previous, previous_value = point, value
            return result

        if name in radial_gradients:
            cx, cy, radius = map(unit, radial_gradients[name])
            cx, cy = minx + (maxx - minx) * cx, miny + (maxy - miny) * cy
            rx, ry = (maxx - minx) * radius, (maxy - miny) * radius
            shapes.append(
                {
                    "kind": "polygon",
                    "points": points,
                    "color": stops[-1][1],
                    "opacity": alpha,
                }
            )
            for band in range(16, 0, -1):
                fraction = band / 16
                t = (band - 0.5) / 16
                first, last = stops[0], stops[-1]
                for a, b in zip(stops, stops[1:]):
                    if a[0] <= t <= b[0]:
                        first, last = a, b
                        break
                ratio = max(0, min(1, (t - first[0]) / max(0.0001, last[0] - first[0])))
                rgb = [round(a + (b - a) * ratio) for a, b in zip(first[1], last[1])]
                circle = [
                    (
                        cx + math.cos(i * math.tau / 32) * rx * fraction,
                        cy + math.sin(i * math.tau / 32) * ry * fraction,
                    )
                    for i in range(32)
                ]
                clipped = clip_polygon(points, circle)
                if len(clipped) >= 3:
                    shapes.append(
                        {
                            "kind": "polygon",
                            "points": clipped,
                            "color": rgb,
                            "opacity": alpha,
                        }
                    )
            return
        for band in range(16):
            t = (band + 0.5) / 16
            first, last = stops[0], stops[-1]
            for a, b in zip(stops, stops[1:]):
                if a[0] <= t <= b[0]:
                    first, last = a, b
                    break
            fraction = max(0, min(1, (t - first[0]) / max(0.0001, last[0] - first[0])))
            rgb = [round(a + (b - a) * fraction) for a, b in zip(first[1], last[1])]
            lower = -1e6 if band == 0 else band / 16
            upper = 1e6 if band == 15 else (band + 1) / 16
            clipped = clip(clip(points, lower, True), upper, False)
            if len(clipped) >= 3:
                shapes.append(
                    {
                        "kind": "polygon",
                        "points": clipped,
                        "color": rgb,
                        "opacity": alpha,
                    }
                )

    def visit(element, matrix=IDENTITY, style=None, inherited_alpha=1):
        tag = element.tag.split("}")[-1]
        if tag in ("script", "foreignObject", "image", "use"):
            raise ValueError(
                "SVG must contain self-contained vector shapes; unsupported element: "
                + tag
            )
        if tag in ("defs", "metadata", "title", "desc", "clipPath"):
            return
        style = dict(style or {"fill": "black", "stroke": "none"})
        style.pop("opacity", None)
        style.update(
            {
                key: element.get(key)
                for key in (
                    "fill",
                    "stroke",
                    "opacity",
                    "fill-opacity",
                    "stroke-opacity",
                    "stroke-width",
                    "fill-rule",
                )
                if element.get(key) is not None
            }
        )
        style.update(
            dict(
                pair.split(":", 1)
                for pair in element.get("style", "").split(";")
                if ":" in pair
            )
        )
        matrix = multiply(matrix, transform(element.get("transform", "")))

        def number(name, default=0):
            return float(element.get(name, default))

        paths = []
        if tag == "path":
            paths = path_points(element.get("d", ""))
        elif tag in ("polygon", "polyline"):
            values = list(map(float, re.findall(NUM, element.get("points", ""))))
            paths = [(list(zip(values[::2], values[1::2])), tag == "polygon")]
        elif tag == "rect":
            x, y, w, h = number("x"), number("y"), number("width"), number("height")
            paths = [([(x, y), (x + w, y), (x + w, y + h), (x, y + h), (x, y)], True)]
        elif tag == "line":
            paths = [
                ([(number("x1"), number("y1")), (number("x2"), number("y2"))], False)
            ]
        elif tag in ("ellipse", "circle"):
            rx = number("r") if tag == "circle" else number("rx")
            ry = rx if tag == "circle" else number("ry")
            paths = [
                (
                    [
                        (
                            number("cx") + rx * math.cos(i * math.tau / 32),
                            number("cy") + ry * math.sin(i * math.tau / 32),
                        )
                        for i in range(33)
                    ],
                    True,
                )
            ]
        elif tag == "text":
            from tools.artwork.svg_text import text_polygons
            paths = [(polygon, True) for polygon in text_polygons(element, root)]
        elif tag not in ("svg", "g"):
            warnings.add("Skipped " + tag)
        alpha = inherited_alpha * max(0, min(1, float(style.get("opacity", 1))))
        if compact and paths:
            from tools.artwork.svg_paths import path_commands
            def normalized(x, y):
                return ((matrix[0]*x+matrix[2]*y+matrix[4]-ox)/width, (matrix[1]*x+matrix[3]*y+matrix[5]-oy)/height)
            commands = path_commands(element.get("d", "")) if tag == "path" else None
            if tag == "rect" and (number("rx") or number("ry")):
                rx=min(w/2,number("rx",number("ry")));ry=min(h/2,number("ry",rx))
                commands=path_commands(f"M{x+rx} {y} H{x+w-rx} A{rx} {ry} 0 0 1 {x+w} {y+ry} V{y+h-ry} A{rx} {ry} 0 0 1 {x+w-rx} {y+h} H{x+rx} A{rx} {ry} 0 0 1 {x} {y+h-ry} V{y+ry} A{rx} {ry} 0 0 1 {x+rx} {y} Z")
            elif tag in ("rect", "polygon", "polyline") and any(style.get(key, "").startswith("url(") for key in ("fill", "stroke")):
                commands=[("M" if index==0 else "L",*point) for index,point in enumerate(paths[0][0])]
                if paths[0][1]:commands.append(("Z",))
            ellipse = None
            if tag in ("ellipse", "circle"):
                center = normalized(number("cx"), number("cy"))
                ellipse = {"center":center, "axis_x":(matrix[0]*rx/width,matrix[1]*rx/height), "axis_y":(matrix[2]*ry/width,matrix[3]*ry/height)}
            if commands is not None:
                commands = [(c[0], *(v for i in range(1,len(c),2) for v in normalized(c[i],c[i+1]))) for c in commands]
            if commands is not None or ellipse is not None:
                for paint_key, filled in (("fill", True),("stroke",False)):
                    rgb=paint(style.get(paint_key,"black" if filled else "none"))
                    if rgb is None:continue
                    entry={"kind":"ellipse" if ellipse else "path", "color":rgb,"opacity":alpha*float(style.get(paint_key+"-opacity",1)),"fill":filled,"fill_rule":style.get("fill-rule","nonzero"),"stroke_width":float(style.get("stroke-width",element.get("stroke-width",1))) * math.sqrt(abs(matrix[0]*matrix[3]-matrix[1]*matrix[2])) / math.sqrt(width*height)}
                    reference=style.get(paint_key, "")
                    if reference.startswith("url("):
                        gradient_name=reference.split("#",1)[-1].split(")",1)[0]
                        def unit(value):return float(value.rstrip("%"))/(100 if "%" in value else 1)
                        entry["gradient"]={"stops":gradients[gradient_name],"axis":tuple(map(unit,gradient_axes[gradient_name]))}
                        if gradient_name in radial_gradients:entry["gradient"]["radial"]=tuple(map(unit,radial_gradients[gradient_name]))
                    if ellipse:entry.update(ellipse)
                    else:entry["commands"]=commands
                    shapes.append(entry)
                paths=[]
        for points, closed in paths:
            points = [
                (
                    (matrix[0] * x + matrix[2] * y + matrix[4] - ox) / width,
                    (matrix[1] * x + matrix[3] * y + matrix[5] - oy) / height,
                )
                for x, y in points
            ]
            fill = paint(style.get("fill", "black"))
            stroke = paint(style.get("stroke", "none"))
            if fill and len(points) >= 3 and tag != "line":
                fill_alpha = alpha * float(style.get("fill-opacity", 1))
                if style.get("fill", "").startswith("url("):
                    gradient_fill(points, style["fill"], fill_alpha)
                else:
                    shapes.append(
                        {
                            "kind": "polygon",
                            "points": points,
                            "color": fill,
                            "opacity": fill_alpha,
                        }
                    )
            if stroke and len(points) >= 2:
                if closed and points[0] != points[-1]:
                    points.append(points[0])
                shapes.append(
                    {
                        "kind": "line",
                        "points": points,
                        "color": stroke,
                        "opacity": alpha * float(style.get("stroke-opacity", 1)),
                    }
                )
        if tag != "text":
            for child in element:
                visit(child, matrix, style, alpha)

    visit(root)
    bounds = [(0, 0), (1, 0), (1, 1), (0, 1)]
    for shape in shapes:
        if shape["kind"] == "polygon":
            shape["points"] = clip_polygon(shape["points"], bounds)
    shapes = [shape for shape in shapes if shape["kind"] in ("path", "ellipse") or len(shape["points"]) >= 2]
    if len(shapes) > 4000:
        raise ValueError("SVG contains too many shapes.")
    return {"shapes": shapes, "aspect": width / height, "warnings": sorted(warnings)}
