"""Node drawing adapters reuse the game's vector artwork and animation frames."""
from engine.render.vector import VectorCommands


class OpacityCanvas(VectorCommands):
    def __init__(self,canvas,alpha):self.canvas,self.alpha=canvas,alpha
    def __getattr__(self,name):
        if name in ("sprite_world","sprite_screen"):raise AttributeError(name)
        return getattr(self.canvas,name)
    def polygon(self,points,color,alpha=1):self.canvas.polygon(points,color,alpha*self.alpha)
    def rectangle(self,x,y,w,h,color,alpha=1):self.canvas.rectangle(x,y,w,h,color,alpha*self.alpha)
    def line(self,x,y,tx,ty,color,alpha=1):self.canvas.line(x,y,tx,ty,color,alpha*self.alpha)
    def pixel(self,x,y,color,alpha=1):self.canvas.pixel(x,y,color,alpha*self.alpha)
    def screen_pixel(self,x,y,color,alpha=1):self.canvas.screen_pixel(x,y,color,alpha*self.alpha)
    def circle(self,x,y,radius,color,alpha=1):self.canvas.circle(x,y,radius,color,alpha*self.alpha)
    def ellipse(self,x,y,rx,ry,color,alpha=1,**options):self.canvas.ellipse(x,y,rx,ry,color,alpha*self.alpha,**options)
    def path(self,commands,color,alpha=1,**options):self.canvas.path(commands,color,alpha*self.alpha,**options)


def sprite(canvas,name,frame,position,size,alpha=1,game=None):
    import engine.entities as entities
    cls=getattr(entities,name,None)
    target=OpacityCanvas(canvas,alpha) if alpha<1 else canvas
    if cls is not None and (getattr(cls,"_asset_entry",None) or getattr(cls,"_editor_art",False)):
        actor=object.__new__(cls)
        actor.x,actor.y=position;actor.width,actor.height=size
        actor.art_width,actor.art_height=size
        actor.frame=int(frame);actor.animation_time=0;actor.fps=0;actor.loop=False
        actor.draw(game,target)
    else:
        from engine.render import draw_artwork
        draw_artwork(target,name,int(frame),*position,*size)
