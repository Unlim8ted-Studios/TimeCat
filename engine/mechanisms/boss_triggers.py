"""Editor-authored volumes dispatch explicit spider encounter beats."""

BOSS_ACTIONS=('start_encounter','start_breaking_wall','break_wall','enter_shaft','start_tunnel','start_acid',
              'start_climb','attempt_climb_wall','burst_wall','final_chamber','enable_attacks','disable_attacks','stab','slam','spit_acid','claw','escape')

class BossTriggerRuntime:
    __timecat_custom__=True
    solid=False
    def __init__(self,world,x=0,y=0,width=8,height=14,action='start_encounter',target='',required_state='',once=True,timelines=('lab','moss')):
        from engine.entities import Entity
        Entity.__init__(self,x,y,width,height,1)
        self.world=world;self.action=action;self.target=target;self.required_state=required_state;self.once=once;self.timelines=tuple(timelines)
        self.enabled=True;self.fired=False;self._inside=False;self._generation=None
    def update(self,game,dt):
        boss=getattr(self.world.scene,'boss',None)
        if boss is None or getattr(game,'_editor_visual_only',False):return
        generation=getattr(boss,'trigger_generation',0)
        if self._generation!=generation:self._generation=generation;self.fired=False;self._inside=False
        active=self.enabled and self.world.timeline in self.timelines
        p=game.player;inside=active and p.x+p.width>self.x and p.x<self.x+self.width and p.y+p.height>self.y and p.y<self.y+self.height
        ready=not self.required_state or boss.state in self.required_state.split(',')
        if inside and not self._inside and ready and (not self.once or not self.fired):
            self.activate(game,boss);self.fired=True
        self._inside=inside if ready else False
    def activate(self,game,boss=None):
        boss=boss or self.world.scene.boss
        if self.action not in BOSS_ACTIONS:raise ValueError('Unknown boss action: '+str(self.action))
        states={'start_encounter':'breach','start_breaking_wall':'breach','enter_shaft':'shaft','start_tunnel':'tunnel','start_climb':'climb','final_chamber':'final','escape':'escape'}
        if self.action in states:boss.change_state(states[self.action])
        if self.action=='start_encounter':boss.trying_wall=False
        if self.action=='start_breaking_wall':
            boss.trying_wall=False;boss.break_target=self.target or 'boss_escape_wall';boss.allow_wall_break=False
            boss.begin_attack('slam');boss.directed_focus=None;boss.reveal_remaining=0
        if self.action in ('stab','slam','spit_acid'):boss.begin_attack('acid' if self.action=='spit_acid' else self.action)
        if self.action=='claw':boss.claw()
        if self.action=='enter_shaft':boss.piston_seen=True
        if self.action=='start_tunnel':
            boss.acid_front=self.x;boss.acid_active=False;boss.claw()
        if self.action=='start_acid':boss.start_acid_reveal()
        if self.action in ('start_climb','attempt_climb_wall'):boss.attempt_climb(self.target)
        if self.action=='enter_shaft':boss.claw()
        if self.action in ('start_encounter','start_breaking_wall','enable_attacks'):boss.attacks_enabled=True
        if self.action=='disable_attacks':boss.attacks_enabled=False;boss.attack=None
        if self.action=='break_wall':
            wall=self.world.level_objects.get(self.target or 'boss_escape_wall')
            if wall is None:return
            boss.trying_wall=False;boss.allow_wall_break=True;boss.break_target=self.target or 'boss_escape_wall';boss.change_state('breach')
            if boss.attack is None or boss.attack_resolved:boss.begin_attack('slam')
        if self.action=='burst_wall':boss.release_climb(self.target)
        self.world.external_signals['boss:'+self.action]=True
    def draw(self,game,canvas):pass
