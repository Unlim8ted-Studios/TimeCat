"""Tilde-accessible debug controls, kept out of the normal gameplay HUD."""
class DebugPanel:
    def __init__(self,pygame,game):
        self.pg=pygame;self.query='';self.selection=0;self.scroll=0;self.rows=[];self.buttons=[]
        scene=getattr(game,'dungeon',None)
        levels=getattr(scene,'layout',None)
        if levels is None:
            from engine.content.levels import read_document
            from engine.content.files import ROOT
            levels=read_document(ROOT/'content/levels')['levels']
        origin_name=next((level['name'] for level in levels if level.get('scene')=='origin'),'House / forest')
        self.levels=[] if getattr(scene,'custom_campaign',False) else [('forest',origin_name),('collapse','Forest collapse')]
        self.levels.extend((level['id'],level['name'])for level in levels if level.get('scene')!='origin')
        self.font=pygame.font.Font(None,25);self.small=pygame.font.Font(None,20)
        pygame.key.start_text_input()

    def filtered(self):
        query=self.query.casefold()
        return [(key,name)for key,name in self.levels if query in (key+' '+name).casefold()]

    def close(self):self.pg.key.stop_text_input()

    def process(self,event):
        pg=self.pg;levels=self.filtered()
        if event.type==pg.TEXTINPUT:
            # The key opening this panel must not become a search character.
            self.query+=''.join(c for c in event.text if c not in '`~');self.selection=self.scroll=0
        elif event.type==pg.KEYDOWN:
            if event.key==pg.K_ESCAPE:return ('resume',None)
            if event.key==pg.K_BACKSPACE:self.query=self.query[:-1];self.selection=self.scroll=0
            elif event.key in (pg.K_UP,pg.K_DOWN):
                self.selection=max(0,min(max(0,len(levels)-1),self.selection+(-1 if event.key==pg.K_UP else 1)))
            elif event.key in (pg.K_RETURN,pg.K_KP_ENTER) and levels:return ('level',levels[self.selection][0])
        elif event.type==pg.MOUSEWHEEL:
            self.selection=max(0,min(max(0,len(levels)-1),self.selection-event.y*3))
        elif event.type==pg.MOUSEBUTTONDOWN and event.button==1:
            for rect,action in self.buttons:
                if rect.collidepoint(event.pos):
                    if action=='level':return ('level',levels[self.selection][0]) if levels else None
                    return (action,None)
            for rect,index in self.rows:
                if rect.collidepoint(event.pos):
                    self.selection=index
                    if getattr(event,'clicks',1)>1:return ('level',levels[index][0])

    def draw(self,screen,game,fps=0):
        pg=self.pg;w,h=screen.get_size()
        shade=pg.Surface((w,h),pg.SRCALPHA);shade.fill((5,12,15,215));screen.blit(shade,(0,0))
        panel=pg.Rect(0,0,min(760,w-24),min(680,h-24));panel.center=(w//2,h//2)
        pg.draw.rect(screen,'#17292d',panel,border_radius=10);pg.draw.rect(screen,'#688b83',panel,1,border_radius=10)
        screen.blit(self.font.render('Debug / level selector',True,'#e3e8ca'),(panel.x+16,panel.y+14))
        stats=f'{fps:.0f} FPS   |   {getattr(game,"stage","")}   |   simulation paused'
        screen.blit(self.small.render(stats,True,'#9db7b0'),(panel.x+16,panel.y+44))
        search=pg.Rect(panel.x+14,panel.y+70,panel.w-28,30);pg.draw.rect(screen,'#0c191e',search,border_radius=4)
        screen.blit(self.small.render(self.query or 'Type to search levels...',True,'#e2d7ad' if self.query else '#819a96'),(search.x+8,search.y+7))
        levels=self.filtered();visible=max(1,(panel.h-168)//29)
        self.selection=min(self.selection,max(0,len(levels)-1))
        self.scroll=max(0,min(self.scroll,self.selection))
        if self.selection>=self.scroll+visible:self.scroll=self.selection-visible+1
        self.rows=[]
        for index in range(self.scroll,min(len(levels),self.scroll+visible)):
            key,name=levels[index];rect=pg.Rect(panel.x+14,panel.y+110+(index-self.scroll)*29,panel.w-28,27)
            if index==self.selection:pg.draw.rect(screen,'#365650',rect,border_radius=4)
            label=f'{name}  /  {key}'
            while self.small.size(label)[0]>rect.w-16 and len(label)>3:label=label[:-4]+'...'
            screen.blit(self.small.render(label,True,'#e3e4c7'),(rect.x+8,rect.y+5));self.rows.append((rect,index))
        self.buttons=[]
        for i,(text,action) in enumerate((('Resume','resume'),('Load level','level'),('Step','step'),('Editor','editor'))):
            width=(panel.w-38)//4;rect=pg.Rect(panel.x+14+i*(width+3),panel.bottom-43,width,29)
            pg.draw.rect(screen,'#304b49',rect,border_radius=4);label=self.small.render(text,True,'#e5e1be')
            screen.blit(label,label.get_rect(center=rect.center));self.buttons.append((rect,action))
