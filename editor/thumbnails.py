"""Cached native thumbnails using the same schematic renderer as world editing."""
import copy
from types import SimpleNamespace


class Thumbnails:
    def __init__(self,editor):self.editor=editor;self.cache={}

    def get(self,entry):
        key=(entry['kind'],entry.get('class'),bool(entry.get('timebox')))
        if key in self.cache:return self.cache[key]
        from editor.object_factory import make_object
        from editor.world_tools import bounds
        from editor.scene_view import draw_scene
        editor=self.editor;pg=editor.pg
        surface=pg.Surface((82,48));record=make_object(entry,0,0,'moss',{'objects':[],'floor':0})
        if record['type']=='wire':record['route']=[[0,1],[0,4],[12,4],[12,7]]
        x,y,w,h=bounds(record);width=max(10,w*1.25,h*82/48*1.25);height=width*48/82
        camera=SimpleNamespace(x=x+w/2-width/2,y=y+h/2-height/2,visible_width=width,visible_height=height,shake_time=0)
        area=surface.get_rect()
        def world_screen(px,py):return (px-camera.x)/width*82,48-(py-camera.y)/height*48
        game=copy.copy(editor.game);game.camera=camera
        preview=SimpleNamespace(pg=pg,screen=surface,game=game,preview_timeline='moss',object_id=None,
            project=SimpleNamespace(level={'objects':[record],'left':-10000,'right':10000}),world_screen=world_screen,
            label=lambda text,pos,color,small=False:None)
        draw_scene(preview,area)
        if entry.get('entity_class')=='Fan':
            from engine.entities import Fan
            from engine.render.render_full import NativeCanvas,ArtworkCache
            world=SimpleNamespace(game=game,timeline='moss')
            defaults={k:v for k,v in entry.get('defaults',{}).items() if k not in ('x','y','world')}
            actor=Fan(world,0,0,**defaults)
            if not hasattr(self,'artwork'):self.artwork=ArtworkCache(pg)
            surface.fill('#101f1c')
            actor.draw(game,NativeCanvas(pg,surface,camera,self.artwork))
        if entry.get('asset'):
            import engine.entities as entities
            from engine.render.render_full import NativeCanvas,ArtworkCache
            cls=getattr(entities,entry.get('class',entry.get('entity_class')))
            actor=cls(0,0,**entry.get('defaults',{}))
            if not hasattr(self,'artwork'):self.artwork=ArtworkCache(pg)
            actor.draw(game,NativeCanvas(pg,surface,camera,self.artwork))
        self.cache[key]=surface
        return surface
