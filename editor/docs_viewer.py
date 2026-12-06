"""Native documentation window backed by the authored Markdown guides."""
from editor import documentation
import re


class DocsViewer:
    def __init__(self,widgets):
        self.widgets=widgets;self.pg=widgets.pg;self.gui=widgets.gui;self.manager=widgets.manager
        pg=self.pg;gui=self.gui;w,h=widgets.editor.screen.get_size()
        self.window=gui.elements.UIWindow(pg.Rect(35,40,max(600,w-70),max(420,h-80)),self.manager,window_display_title='TimeCat documentation',resizable=True)
        self.window.set_blocking(True);self.closed=False;self.current='README.md';self.history=[]
        self.search=gui.elements.UITextEntryLine(pg.Rect(10,10,235,30),self.manager,container=self.window)
        self.back=gui.elements.UIButton(pg.Rect(255,10,80,30),'Back',self.manager,container=self.window)
        self.previous=gui.elements.UIButton(pg.Rect(345,10,120,30),'Previous guide',self.manager,container=self.window)
        self.next=gui.elements.UIButton(pg.Rect(475,10,120,30),'Next guide',self.manager,container=self.window)
        self.list=gui.elements.UISelectionList(pg.Rect(10,50,235,max(200,h-190)),[],self.manager,container=self.window)
        self.body=gui.elements.UITextBox('',pg.Rect(255,50,max(310,w-365),max(200,h-190)),self.manager,container=self.window,object_id='#documentation_body')
        self.populate();self.open('README.md',False)

    def populate(self):
        pages=documentation.search(self.search.get_text());self.pages={entry['title']:entry['path'] for entry in pages}
        self.list.set_item_list(list(self.pages))

    def open(self,path,push=True):
        path=path.split('#',1)[0] or self.current
        if push and path!=self.current:self.history.append(self.current)
        resolved=documentation.locate(path);path=resolved.relative_to(documentation.ROOT).as_posix()
        text=resolved.read_text(encoding='utf-8');self.current=path
        self.sections=[text]
        self.section=0;self._layout_size=None;self.layout();self.show_section()

    def layout(self):
        width,height=self.window.get_container().get_size()
        size=(width,height)
        if size==getattr(self,'_layout_size',None):return
        self._layout_size=size
        navigation=min(235,max(160,width//4))
        self.search.set_dimensions((navigation,30));self.list.set_dimensions((navigation,max(100,height-65)))
        self.body.set_relative_position((navigation+20,50));self.body.set_dimensions((max(200,width-navigation-30),max(100,height-65)))
        for button,x,w in ((self.back,navigation+20,70),(self.previous,navigation+100,120),(self.next,navigation+230,120)):
            button.set_relative_position((x,10));button.set_dimensions((w,30))
        if hasattr(self,'sections'):self.show_section()

    def show_section(self):
        self.body.set_text(documentation.render(self.sections[self.section],self.current,True,max(100,self.body.rect.w-120)))
        self.window.set_display_title('TimeCat documentation / '+self.current)

    def close(self):self.window.kill();self.closed=True

    def process(self,event):
        gui=self.gui;pg=self.pg
        if event.type==gui.UI_WINDOW_CLOSE and event.ui_element==self.window:self.close()
        elif event.type==pg.KEYDOWN and event.key==pg.K_ESCAPE:self.close()
        elif event.type==gui.UI_TEXT_ENTRY_CHANGED and event.ui_element==self.search:self.populate()
        elif event.type==gui.UI_SELECTION_LIST_NEW_SELECTION and event.ui_element==self.list:self.open(self.pages[event.text])
        elif event.type==gui.UI_BUTTON_PRESSED and event.ui_element==self.back and self.history:self.open(self.history.pop(),False)
        elif event.type==gui.UI_BUTTON_PRESSED and event.ui_element in (self.next,self.previous):
            pages=[page['path'] for page in documentation.catalog()]
            index=pages.index(self.current)
            self.open(pages[max(0,min(len(pages)-1,index+(1 if event.ui_element==self.next else -1)))])
        elif event.type==gui.UI_TEXT_BOX_LINK_CLICKED and event.ui_element==self.body:
            if not event.link_target.startswith(('http:','https:','#')):self.open(event.link_target)
        return True
