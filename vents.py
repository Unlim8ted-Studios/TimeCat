"""Shared vent covers, broken-cover trajectories, and climbing paw targets."""
import math
from render import RotatedCanvas


def draw_vent(canvas, x, y, opened=False, cover_time=None, direction=1):
    canvas.rectangle(x - .5, y - .5, 7, 6, (69, 83, 86))
    canvas.rectangle(x, y, 6, 5, (8, 15, 18))
    if not opened:
        draw_cover(canvas, x, y)
    if cover_time is not None:
        t = cover_time
        cx = x + direction * t * 17
        cy = y + t * 10 - 18 * t * t
        draw_cover(RotatedCanvas(canvas, cx + 3, cy + 2.5, t * 260), cx, cy)


def draw_cover(canvas, x, y):
    canvas.rectangle(x, y, 6, 5, (107, 127, 129))
    for index in range(5):
        canvas.line(x + .6, y + .6 + index * .85, x + 5.4, y + .6 + index * .85, (34, 48, 51))
    for dx in (.3, 5.7):
        for dy in (.3, 4.7):
            canvas.circle(x + dx, y + dy, .15, (173, 185, 178))


def climb_pose(player, x, y, time):
    player.x, player.y = x - 3, y
    player.facing_direction = 1
    player.wall_contact = 1
    player.paw_targets = {
        0: (x + .6, y + .5 + math.sin(time * 9) * .5),
        1: (x + .6, y + 3 + math.sin(time * 9 + math.pi) * .5),
    }
