"""Isolated, deterministic graph preview rebuilt from authored data on backward seek.

The factory reconstructs engine resources; live Game objects are never deep-copied.
Preview currently replays from the initial snapshot rather than caching world copies.
"""
import ast
import copy
import random
from contextlib import contextmanager

from engine.content.graph import compile_function
from engine.content.ids import new_id


class TimelinePreview:
    STEP=1/120
    MAX_STEPS=120*60*10

    def __init__(self,definition,factory):
        self.definition=copy.deepcopy(definition);self.factory=factory
        start=new_id('preview')
        graph={'nodes':[{'id':start,'op':'event.initialize'},self.definition],
               'links':[{'from':[start,'exec'],'to':[definition['id'],'start']}]}
        namespace={}
        tree=ast.Module(body=[compile_function(graph,'initialize','initialize'),compile_function(graph,'update')],type_ignores=[])
        exec(compile(ast.fix_missing_locations(tree),'<timeline-preview>','exec'),namespace)
        self.initialize=namespace['initialize'];self.update=namespace['update'];self.time=0
        self.random_state=random.Random(0).getstate();self.reset()

    @contextmanager
    def rng(self):
        previous=random.getstate();random.setstate(self.random_state)
        try:yield
        finally:self.random_state=random.getstate();random.setstate(previous)

    def reset(self):
        from engine.scene_audio import SceneAudio
        SceneAudio.stop_music();self.random_state=random.Random(0).getstate()
        with self.rng():
            self.scene,self.game,self.owner=self.factory()
            self.game._timecat_preview_seeking=True
            self.initialize(self.scene,self.game,0,self.owner)
            self.update(self.scene,self.game,0,self.owner)
        self.time=0;self.elapsed=0

    def advance(self,dt,seeking=False):
        self.game._timecat_preview_seeking=seeking
        try:
            with self.rng():
                self.update(self.scene,self.game,dt,self.owner)
                if self.owner is not None and hasattr(self.owner,'_graph_camera'):
                    self.owner.camera(self.game.camera,dt)
                dialogue=getattr(self.scene,'dialogue',None)
                if dialogue is not None:
                    dialogue.update(self.game,dt)
                    if dialogue.finished:self.scene.dialogue=None;self.scene.popup=False
            self.elapsed+=dt
            host=self.owner if self.owner is not None else self.scene
            states=[ctx.timelines[self.definition['id']] for ctx in getattr(host,'_timecat_contexts',{}).values() if self.definition['id'] in ctx.timelines]
            self.time=states[0].time if states else self.time+dt
        finally:self.game._timecat_preview_seeking=False

    def seek(self,time):
        time=max(0,min(self.definition.get('duration',1),time))
        if time/self.STEP>self.MAX_STEPS:raise ValueError('Preview seek exceeds deterministic replay limit')
        self.reset()
        steps=int(time/self.STEP)
        for _ in range(steps):self.advance(self.STEP,True)
        remainder=time-steps*self.STEP
        if remainder>1e-10:self.advance(remainder,True)

    def close(self):
        from engine.scene_audio import SceneAudio
        SceneAudio.stop_music();self.game._timecat_preview_seeking=False
