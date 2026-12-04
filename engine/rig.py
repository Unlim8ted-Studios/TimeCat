"""World-space targets for the cat's existing hip/knee/paw limb chains."""
import math
from engine.helpers import clamp
from render import FONT


def solve_limb(hip, target, upper=1.7, lower=1.7, bend=1):
    dx, dy = target[0] - hip[0], target[1] - hip[1]
    distance = max(.001, math.hypot(dx, dy))
    reach = min(distance, upper + lower - .001)
    ux, uy = dx / distance, dy / distance
    along = (upper * upper - lower * lower + reach * reach) / (2 * reach)
    height = math.sqrt(max(0, upper * upper - along * along))
    knee = (hip[0] + ux * along - uy * height * bend,
            hip[1] + uy * along + ux * height * bend)
    return knee, (hip[0] + ux * reach, hip[1] + uy * reach)


WARNING_TEXT = "DON'T TRUST HIM. KEEP IT ALIVE."


def blood_strokes(x, y, scale=.3):
    strokes = []
    for index, character in enumerate(WARNING_TEXT):
        glyph = FONT.get(character, "0" * 15)
        for bit, value in enumerate(glyph):
            if value == "1":
                px = x + (index * 4 + bit % 3) * scale
                py = y + (4 - bit // 3) * scale
                strokes.append(((px, py), (px + scale * .85, py)))
    return strokes


def writing_target(strokes, progress):
    cursor = clamp(progress, 0, .999999) * len(strokes)
    index = int(cursor)
    start, end = strokes[index]
    t = cursor - index
    return start[0] + (end[0] - start[0]) * t, start[1] + (end[1] - start[1]) * t
