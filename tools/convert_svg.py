"""Build ordinary Python canvas calls from imported SVG geometry."""

import argparse
import ast
from pathlib import Path
import re
from tools.svg_shapes import compile_svg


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
    lines = [f"def {name}(canvas, x, y, width, height):"]
    for shape in shapes:
        points = shape.get("points", [])
        color = repr(tuple(shape["color"]))
        alpha = shape.get("opacity", 1)
        suffix = ", " + number(alpha) if alpha != 1 else ""
        if shape["kind"] in ("path", "ellipse"):
            options = suffix
            if shape.get("gradient"):options += ", gradient=" + repr(shape["gradient"])
            if not shape.get("fill", True):options += ", fill=False, stroke_width=" + number(shape["stroke_width"]) + " * (width * height) ** 0.5"
            if shape["kind"] == "path":
                lines.append("    canvas.path([")
                for command in shape["commands"]:
                    values=[repr(command[0])]+[term("x" if i%2 else "y",v if i%2 else 1-v,"width" if i%2 else "height") for i,v in enumerate(command[1:],1)]
                    lines.append("        ("+", ".join(values)+("," if len(values)==1 else "")+"),")
                if shape.get("fill_rule") == "evenodd":options += ", fill_rule='evenodd'"
                lines.append("    ], "+color+options+")")
            else:
                cx,cy=shape["center"];ux,uy=shape["axis_x"];vx,vy=shape["axis_y"]
                lines.append("    canvas.ellipse("+", ".join((term("x",cx,"width"),term("y",1-cy,"height"),"0", "0",color))+options+", axis_x=("+number(ux)+" * width, "+number(-uy)+" * height), axis_y=("+number(vx)+" * width, "+number(-vy)+" * height))")
        elif shape["kind"] == "polygon":
            unique = list(
                dict.fromkeys((round(px, 8), round(py, 8)) for px, py in points)
            )
            xs = sorted(set(px for px, py in unique))
            ys = sorted(set(py for px, py in unique))
            if len(unique) == 4 and len(xs) == 2 and len(ys) == 2:
                lines.append(
                    "    canvas.rectangle("
                    + ", ".join(
                        (
                            term("x", xs[0], "width"),
                            term("y", 1 - ys[1], "height"),
                            number(xs[1] - xs[0]) + " * width",
                            number(ys[1] - ys[0]) + " * height",
                            color,
                        )
                    )
                    + suffix
                    + ")"
                )
            elif len(points) >= 3:
                lines.append("    canvas.polygon([")
                lines.extend(
                    "        ("
                    + term("x", px, "width")
                    + ", "
                    + term("y", 1 - py, "height")
                    + "),"
                    for px, py in points
                )
                lines.append("    ], " + color + suffix + ")")
        elif len(points) == 2:
            first,last = points
            lines.append("    canvas.line("+", ".join((term("x",first[0],"width"),term("y",1-first[1],"height"),term("x",last[0],"width"),term("y",1-last[1],"height"),color))+suffix+")")
        else:
            lines.append("    canvas.path([")
            for index, (px,py) in enumerate(points):
                lines.append("        ("+repr("M" if index==0 else "L")+", "+term("x",px,"width")+", "+term("y",1-py,"height")+"),")
            lines.append("    ], "+color+suffix+", fill=False)")
    if len(lines) == 1:
        lines.append("    pass")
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
