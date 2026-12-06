"""Responsive in-game pause menu with keyboard and mouse navigation."""
class PauseMenu:
    def __init__(self,pygame,game):
        self.pg=pygame;self.game=game;self.index=0;self.settings=False;self.buttons=[]
        self.font=pygame.font.Font(None,30);self.heading=pygame.font.Font(None,48)
        if pygame.mixer.get_init():pygame.mixer.pause();pygame.mixer.music.pause()

    def entries(self):
        p=getattr(self.game,'preferences',{})
        if self.settings:return [f"Frame limit: {p.get('fps',60)}",f"Sound: {round(p.get('sound_volume',.6)*100)}%",f"Music: {round(p.get('music_volume',.5)*100)}%",'Reduced motion: '+('On' if p.get('reduced_motion') else 'Off'),'GPU rendering: '+('On' if p.get('gpu',True) else 'Off'),'Back']
        return ['Resume','Settings','Restart checkpoint','Main menu','Quit game']

    def activate(self):
        if not self.settings:
            if self.index==1:self.settings=True;self.index=0;return
            return ('resume','settings','restart','main_menu','quit')[self.index]
        p=self.game.preferences=getattr(self.game,'preferences',{})
        if self.index==0:
            values=[25,30,60];p['fps']=values[(values.index(p.get('fps',60))+1)%3] if p.get('fps',60) in values else 60
        elif self.index in (1,2):
            key='sound_volume' if self.index==1 else 'music_volume';p[key]=round((p.get(key,.6 if self.index==1 else .5)+.1)%1.1,1)
            if self.pg.mixer.get_init():self.pg.mixer.music.set_volume(p.get('music_volume',.5))
        elif self.index==3:p['reduced_motion']=not p.get('reduced_motion',False)
        elif self.index==4:p['gpu']=not p.get('gpu',True)
        else:self.settings=False;self.index=0

    def process(self,event):
        pg=self.pg
        if event.type==pg.KEYDOWN:
            if event.key in (pg.K_ESCAPE,pg.K_p):
                if self.settings:self.settings=False;self.index=0;return
                return 'resume'
            if event.key in (pg.K_UP,pg.K_w):self.index=(self.index-1)%len(self.entries())
            elif event.key in (pg.K_DOWN,pg.K_s):self.index=(self.index+1)%len(self.entries())
            elif event.key in (pg.K_RETURN,pg.K_SPACE,pg.K_RIGHT):return self.activate()
        if event.type in (pg.MOUSEMOTION,pg.MOUSEBUTTONDOWN):
            for i,rect in enumerate(self.buttons):
                if rect.collidepoint(event.pos):
                    self.index=i
                    if event.type==pg.MOUSEBUTTONDOWN and event.button==1:return self.activate()

    def draw(self,screen):
        pg=self.pg;w,h=screen.get_size()
        shade=pg.Surface((w,h),pg.SRCALPHA);shade.fill((4,12,13,205));screen.blit(shade,(0,0))
        width=min(420,max(240,w-48));row=max(14,min(48,(h-110)//len(self.entries())));height=row*len(self.entries())+100
        font=pg.font.Font(None,min(30,max(16,row-7)))
        panel=pg.Rect((w-width)//2,(h-height)//2,width,height)
        pg.draw.rect(screen,'#172b2b',panel,border_radius=14);pg.draw.rect(screen,'#647d6c',panel,1,border_radius=14)
        title=self.heading.render('Settings' if self.settings else 'Paused',True,'#e7e8cc');screen.blit(title,title.get_rect(center=(w//2,panel.y+38)))
        self.buttons=[]
        for i,text in enumerate(self.entries()):
            rect=pg.Rect(panel.x+20,panel.y+76+i*row,width-40,row-5);self.buttons.append(rect)
            if i==self.index:pg.draw.rect(screen,'#39584d',rect,border_radius=6)
            label=font.render(text,True,'#ede5bb' if i==self.index else '#a9b9aa');screen.blit(label,label.get_rect(center=rect.center))

    def close(self):
        if self.pg.mixer.get_init():self.pg.mixer.unpause();self.pg.mixer.music.unpause()
