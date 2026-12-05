"""Project picker shown before entering the native workshop."""

from render.display import set_mode
from pathlib import Path
from editor import project_library as library


class ProjectPicker:
    def __init__(self,pg,screen):
        import pygame_gui as gui
        import pygame.freetype
        pygame.freetype.init()
        from editor.theme import apply_theme
        pg.font.init();pg.display.set_caption('TimeCat | Projects')
        from content.assets import set_window_icon
        set_window_icon(pg)
        self.pg=pg;self.gui=gui;self.screen=screen;self.manager=gui.UIManager(screen.get_size());apply_theme(pg,self.manager)
        self.result=None;self.running=True;self.quit_requested=False;self.modal=None;self.status='';self.items=[];self.selected=None
        self.widgets=[];self.build()

    def build(self):
        for widget in self.widgets:widget.kill()
        self.widgets=[];pg=self.pg;gui=self.gui;w,h=self.screen.get_size();x=max(24,(w-780)//2);width=min(780,w-48)
        self.title=pg.font.SysFont('segoeui',30,bold=True);self.font=pg.font.SysFont('segoeui',15)
        def keep(widget):self.widgets.append(widget);return widget
        self.items=library.projects();self.labels={};counts={}
        for item in self.items:
            base=item['metadata']['name']+('  /  unavailable in releases' if not item['enabled'] else '  /  official' if item['metadata'].get('official') else '')
            counts[base]=counts.get(base,0)+1
            label=base if counts[base]==1 else base+' ('+str(counts[base])+')'
            self.labels[label]=item
        self.list=keep(gui.elements.UISelectionList(pg.Rect(x,150,width,max(130,h-300)),list(self.labels),self.manager))
        self.open=keep(gui.elements.UIButton(pg.Rect(x,h-125,135,34),'Open project',self.manager));self.open.disable()
        self.create=keep(gui.elements.UIButton(pg.Rect(x+145,h-125,135,34),'Create project',self.manager))
        self.folder=keep(gui.elements.UIButton(pg.Rect(x+290,h-125,135,34),'Open folder',self.manager))
        self.cancel=keep(gui.elements.UIButton(pg.Rect(x+width-100,h-125,100,34),'Back',self.manager))
        self.left=x

    def choose(self,item):
        if not item['enabled']:
            self.status='The official TimeCat project is unavailable in this release. Create or open your own project.';return
        self.result=library.resolve_level(item['root']);library.remember(item['root']);self.running=False

    def close_modal(self):
        if self.modal:self.modal.kill()
        self.modal=None

    def process(self,event):
        pg=self.pg;gui=self.gui
        self.manager.process_events(event)
        try:
            if event.type==pg.QUIT:self.quit_requested=True;self.running=False
            elif event.type==pg.VIDEORESIZE:
                self.close_modal();self.screen=set_mode(pg,(max(900,event.w),max(600,event.h)),pg.RESIZABLE);self.manager.set_window_resolution(self.screen.get_size());self.build()
            elif event.type==pg.KEYDOWN and event.key==pg.K_ESCAPE:
                if self.modal:self.close_modal()
                else:self.running=False
            elif event.type==gui.UI_SELECTION_LIST_NEW_SELECTION and event.ui_element==self.list:
                self.selected=self.labels[event.text]
                self.open.enable() if self.selected['enabled'] else self.open.disable()
                self.status=str(self.selected['root']) if self.selected['enabled'] else 'Official TimeCat editing is disabled in releases.'
            elif event.type==gui.UI_SELECTION_LIST_DOUBLE_CLICKED_SELECTION and event.ui_element==self.list:self.choose(self.labels[event.text])
            elif event.type==gui.UI_BUTTON_PRESSED:
                if event.ui_element==self.cancel:self.running=False
                elif event.ui_element==self.open and self.selected:self.choose(self.selected)
                elif event.ui_element==self.create:
                    self.close_modal();w,h=self.screen.get_size()
                    self.modal=gui.elements.UIWindow(pg.Rect((w-480)//2,(h-210)//2,480,210),self.manager,window_display_title='Create project');self.modal.set_blocking(True)
                    self.name=gui.elements.UITextEntryLine(pg.Rect(15,20,410,32),self.manager,container=self.modal);self.name.set_text('My project');self.name.focus()
                    self.confirm=gui.elements.UIButton(pg.Rect(15,80,135,34),'Create',self.manager,container=self.modal)
                elif event.ui_element==getattr(self,'confirm',None) and self.modal:
                    root=library.create(self.name.get_text());self.result=library.resolve_level(root);library.remember(root);self.running=False
                elif event.ui_element==self.folder:
                    self.close_modal();w,h=self.screen.get_size()
                    self.modal=gui.windows.UIFileDialog(pg.Rect((w-720)//2,(h-500)//2,720,500),self.manager,window_title='Open project folder',allow_picking_directories=True)
            elif event.type==gui.UI_FILE_DIALOG_PATH_PICKED and event.ui_element==self.modal:
                path=Path(event.text);root=path if path.is_dir() else path.parent if path.name=='project.timecat' else path.parent.parent
                self.result=library.resolve_level(root);library.remember(root);self.running=False
            elif event.type==gui.UI_WINDOW_CLOSE and event.ui_element==self.modal:self.close_modal()
        except (ValueError,OSError) as error:self.status=str(error)

    def draw(self):
        self.screen.fill('#111b1d');self.screen.blit(self.title.render('Projects',True,'#d9e7df'),(self.left,48))
        self.screen.blit(self.font.render('Build a campaign, a single chamber, or an experiment.',True,'#9eb9ae'),(self.left,95))
        self.manager.draw_ui(self.screen)
        self.screen.blit(self.font.render(self.status[:110],True,'#d9c18a'),(self.left,self.screen.get_height()-67))
        self.pg.display.flip()

    def tick(self,events=None,elapsed=None):
        for event in self.pg.event.get() if events is None else events:self.process(event)
        self.manager.update(elapsed or 1/60);self.draw()


def select_project(pg,screen):
    if screen.get_width()<900 or screen.get_height()<600:screen=set_mode(pg,(max(1100,screen.get_width()),max(720,screen.get_height())),pg.RESIZABLE)
    app=ProjectPicker(pg,screen);clock=pg.time.Clock()
    while app.running:app.tick(elapsed=min(.1,clock.tick(60)/1000))
    return False if app.quit_requested else app.result
