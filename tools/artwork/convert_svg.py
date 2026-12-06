"""Build ordinary Python canvas calls from imported SVG geometry."""

import argparse
import ast
from pathlib import Path
import re
from tools.artwork.svg_shapes import compile_svg


def number(value):
    return format(float(value), ".7g")


def term(origin, value, dimension):
    if abs(value) < 1e-10:
        return origin
    return (
        origin
        + (" + " if value > 0 else " - ")
        + number(abs(value))
        + " * "
        + dimension
    )


def function_source(name, shapes):
    if not name.isidentifier():
        raise ValueError("Choose a valid Python artwork name.")
    # Each draw remains ordinary primitive calls. Coordinates are transformed once
    # by a canvas adapter, rather than repeating x + value * width at every point.
    lines = [f"def {name}(canvas, x, y, width, height):", "    art = canvas.local(x, y, width, height)"]
    gradients = {}
    for shape in shapes:
        gradient = shape.get("gradient")
        if gradient is not None and repr(gradient) not in gradients:
            key = "gradient_" + str(len(gradients) + 1)
            gradients[repr(gradient)] = key
            lines.append("    " + key + " = " + repr(gradient))

    def values(items):
        return ", ".join(number(value) for value in items)

    def geometry(shape):
        return {key: shape[key] for key in ("kind", "commands", "center", "axis_x", "axis_y") if key in shape}

    index = 0
    while index < len(shapes):
        shape = shapes[index]
        index += 1
        combined = None
        if shape["kind"] in ("path", "ellipse") and shape.get("fill", True) and index < len(shapes):
            following = shapes[index]
            if not following.get("fill", True) and geometry(shape) == geometry(following) and not following.get("gradient"):
                combined = following
                index += 1
        color = repr(tuple(shape["color"]))
        options = ", " + number(shape["opacity"]) if shape.get("opacity", 1) != 1 else ""
        if shape.get("gradient"):
            options += ", gradient=" + gradients[repr(shape["gradient"])]
        if not shape.get("fill", True):
            options += ", fill=False, stroke_width=" + number(shape["stroke_width"])
        if combined:
            options += ", stroke=" + repr(tuple(combined["color"])) + ", stroke_width=" + number(combined["stroke_width"])
            if combined.get("opacity", 1) != 1: options += ", stroke_alpha=" + number(combined["opacity"])
        if shape.get("fill_rule") == "evenodd": options += ", fill_rule='evenodd'"
        kind = shape["kind"]
        if kind == "path":
            commands=[]
            for command in shape["commands"]:
                coords=[v if i%2 else 1-v for i,v in enumerate(command[1:],1)]
                commands.append("(" + repr(command[0]) + (", " + values(coords) if coords else ",") + ")")
            lines.append("    art.path([" + ", ".join(commands) + "], " + color + options + ")")
        elif kind == "ellipse":
            cx,cy=shape["center"];ux,uy=shape["axis_x"];vx,vy=shape["axis_y"]
            if abs(uy) < 1e-12 and abs(vx) < 1e-12:
                lines.append("    art.ellipse("+values((cx,1-cy,abs(ux),abs(vy)))+", "+color+options+")")
            else:
                lines.append("    art.ellipse("+values((cx,1-cy,0,0))+", "+color+options+", axis_x=("+values((ux,-uy))+"), axis_y=("+values((vx,-vy))+"))")
        else:
            points=shape["points"]
            if kind == "polygon":
                unique=list(dict.fromkeys((round(px,8),round(py,8)) for px,py in points))
                xs=sorted({px for px,py in unique});ys=sorted({py for px,py in unique})
                if len(unique)==4 and len(xs)==2 and len(ys)==2:
                    lines.append("    art.rectangle("+values((xs[0],1-ys[-1],xs[-1]-xs[0],ys[-1]-ys[0]))+", "+color+options+")")
                elif len(points)>=3:
                    lines.append("    art.polygon(["+", ".join("("+values((px,1-py))+")" for px,py in points)+"], "+color+options+")")
            elif len(points)==2:
                lines.append("    art.line("+values((points[0][0],1-points[0][1],points[1][0],1-points[1][1]))+", "+color+options+")")
            else:
                commands=["("+repr("M" if i==0 else "L")+", "+values((px,1-py))+")" for i,(px,py) in enumerate(points)]
                lines.append("    art.path(["+", ".join(commands)+"], "+color+options+", fill=False)")
    source = "\n".join(lines) + "\n"
    ast.parse(source)
    return source


def convert(svg, name):
    result = compile_svg(svg)
    result["name"] = name
    result["code"] = function_source(name, compile_svg(svg, compact=True)["shapes"])
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("svg", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--name", default="draw_artwork")
    options = parser.parse_args()
    result = convert(options.svg.read_text(encoding="utf-8"), options.name)
    options.output.write_text(result["code"], encoding="utf-8")
    print("Wrote Python drawing calls to " + str(options.output))


if __name__ == "__main__":
    main()
