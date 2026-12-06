"""Grid-to-RGB packing shared by game and editor presentation."""
from itertools import chain


def rgb_bytes(canvas):
    # Flatten rows and pixels in C, preserving the engine's Y-up grid order.
    return bytes(chain.from_iterable(chain.from_iterable(reversed(canvas.pixels))))
