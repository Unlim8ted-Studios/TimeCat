"""Execute the authored hanging-lamp primitives without per-node draw dispatch."""
import math


class LampArt:
    @staticmethod
    def draw_native(actor,game,canvas):
        from engine.render import RotatedCanvas
        from engine.collisions import support_height
        ax,ay,x,y,angle=actor.position(game)
        canvas.line(ax,ay,x,y+2,(63,42,29))
        canvas.rectangle(ax-.8,ay-.5,1.6,.8,(92,57,35))
        shade=RotatedCanvas(canvas,x,y,math.degrees(angle))
        shade.polygon([(x-4,y),(x+4,y),(x+2,y+4),(x-2,y+4)],(207,137,60))
        shade.line(x-4,y,x+4,y,(243,190,103))
        canvas.circle(x,y-.5,.8,(255,229,154))
        ground=support_height(game,x,.1,y-.1)
        floor=actor.y if ground is None else ground
        canvas.polygon([(x-3,y),(x+3,y),(x+13,floor),(x-13,floor)],(255,192,90),.055)

    _graph_native_callbacks={'draw':draw_native.__func__}
