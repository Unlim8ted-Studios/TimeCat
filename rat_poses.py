"""The rat on all fours, shared by the betrayal and chase."""
import math


def draw_running_rat(canvas, x, y, time=0, running=False):
    canvas.line(x + 2, y + 3, x - 4, y + 2, (128, 94, 67), .8)
    canvas.line(x - 4, y + 2, x - 8, y + 4, (128, 94, 67), .65)
    canvas.ellipse(x + 7, y + 3.6, 5.7, 2.7, (104, 83, 55))
    canvas.ellipse(x + 8, y + 3.1, 4, 1.7, (145, 117, 77))
    for dx, bend in ((3, -2), (5, 1), (11, 2), (13, 2)):
        stride = math.sin(time * 24 + dx) * 1.4 if running else 0
        canvas.line(x + dx, y + 3, x + dx + bend + stride, y + .5, (121, 85, 60), .9)
        canvas.line(x + dx + bend + stride, y + .5, x + dx + bend + 1.5 + stride, y + .4, (175, 121, 98), .7)
    canvas.ellipse(x + 13, y + 5, 2.7, 2.4, (104, 83, 55))
    for dx in (11.5, 14):
        canvas.circle(x + dx, y + 7, 1.3, (118, 83, 58))
        canvas.circle(x + dx, y + 7, .7, (175, 121, 98))
    canvas.ellipse(x + 15.4, y + 4.3, 1.8, .9, (154, 126, 87))
    canvas.circle(x + 16.7, y + 4.4, .35, (50, 32, 28))
    canvas.circle(x + 14.1, y + 5.6, .35, (21, 28, 22))
    canvas.line(x + 15.2, y + 4.5, x + 18.3, y + 5, (175, 147, 110), .6)
