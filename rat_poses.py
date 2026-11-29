"""The rat on all fours, shared by the betrayal and chase."""
import math
from rig import solve_limb


def draw_running_rat(canvas, x, y, time=0, running=False, direction=1):
    canvas = canvas.local(x + (18 if direction < 0 else 0), y, direction, 1)
    x, y = 0, 0
    phase = time * 18
    ground = y
    y += abs(math.sin(phase)) * .6 if running else 0
    canvas.line(x + 2, y + 3, x - 4, y + 2 + math.sin(phase * .7) * (.7 if running else 0), (128, 94, 67), .8)
    canvas.line(x - 4, y + 2 + math.sin(phase * .7) * (.7 if running else 0), x - 8, y + 4, (128, 94, 67), .65)
    canvas.ellipse(x + 7, y + 3.6, 5.7, 2.7, (104, 83, 55))
    canvas.ellipse(x + 8, y + 3.1, 4, 1.7, (145, 117, 77))
    for index, dx in enumerate((3, 5, 11, 13)):
        cycle = (phase / math.tau + (0 if index in (0, 3) else .5)) % 1
        hip = (x + dx, y + 3)
        if running:
            swing = max(0, (cycle - .55) / .45)
            foot = (x + dx + (2.7 - cycle * 5.4), ground + math.sin(swing * math.pi) * 2.2)
        else:
            foot = (x + dx + (-2 if index < 2 else 2), ground + .4)
        knee, paw = solve_limb(hip, foot, 2.4, 2.4, bend=-1 if index < 2 else 1)
        canvas.line(*hip, *knee, (104, 73, 52), .95)
        canvas.line(*knee, *paw, (137, 94, 66), .95)
        canvas.line(*paw, paw[0] + 1.2, paw[1], (175, 121, 98), .8)
    canvas.ellipse(x + 13, y + 5, 2.7, 2.4, (104, 83, 55))
    for dx in (11.5, 14):
        canvas.circle(x + dx, y + 7, 1.3, (118, 83, 58))
        canvas.circle(x + dx, y + 7, .7, (175, 121, 98))
    canvas.ellipse(x + 15.4, y + 4.3, 1.8, .9, (154, 126, 87))
    canvas.circle(x + 16.7, y + 4.4, .35, (50, 32, 28))
    canvas.circle(x + 14.1, y + 5.6, .35, (21, 28, 22))
    canvas.line(x + 15.2, y + 4.5, x + 18.3, y + 5, (175, 147, 110), .6)
