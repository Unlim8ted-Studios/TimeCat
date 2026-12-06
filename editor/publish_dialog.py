"""Publication preferences engine.ui. This is a local draft, with no upload service."""
from editor import project_library as library


class PublishDialog:
    def __init__(self,widgets):
        self.widgets=widgets;self.editor=widgets.editor;self.pg=widgets.pg;self.gui=widgets.gui
        from engine.content.files import project_root
        self.root=getattr(self.editor.project,'root',None) or project_root(self.editor.project.path) or self.editor.project.path.parent.parent
        self.data=library.metadata(self.root)
        if self.data.get('official') and not library.official_editing_allowed():raise ValueError('Create your own project before publishing. The official TimeCat campaign is not publishable here.')
        widgets.close();pg=self.pg;gui=self.gui;w,h=self.editor.screen.get_size();width=min(620,w-60);height=min(650,h-60)
        self.window=gui.elements.UIWindow(pg.Rect((w-width)//2,(h-height)//2,width,height),widgets.manager,window_display_title='Update project' if self.data.get('publishing',{}).get('publication_id') else 'Publish project')
        self.window.set_blocking(True);body_height=self.window.get_container().get_rect().h;self.closed=False;self.settings=dict(self.data.get('publishing',{}));self.controls={}
        scroll=gui.elements.UIScrollingContainer(pg.Rect(8,8,width-45,body_height-101),widgets.manager,container=self.window)
        gui.elements.UITextBox('Choose how people can find and reuse your project.<br><b>Publishing is a placeholder.</b> Nothing will be uploaded or shared.',pg.Rect(4,0,width-75,75),widgets.manager,container=scroll)
        y=82
        def label(text):
            nonlocal y
            gui.elements.UILabel(pg.Rect(4,y,width-85,24),text,widgets.manager,container=scroll);y+=25
        label('Project title');self.title=gui.elements.UITextEntryLine(pg.Rect(4,y,width-85,30),widgets.manager,container=scroll);self.title.set_text(self.settings.get('title',self.data['name']));y+=40
        label('Description');self.description=gui.elements.UITextEntryBox(pg.Rect(4,y,width-85,80),'',widgets.manager,container=scroll);self.description.set_text(self.settings.get('description',''));y+=90
        label('Who can access it?');self.visibility=gui.elements.UIDropDownMenu(['Private','Unlisted','Public'],self.settings.get('visibility','Private'),pg.Rect(4,y,width-85,30),widgets.manager,container=scroll);y+=42
        for key,text,default in [('allow_editing','Allow other people to edit and remix',False),('allow_redistribution','Allow other people to share copies',False),('require_attribution','Require credit when reused',True)]:
            self.settings.setdefault(key,default)
            button=gui.elements.UIButton(pg.Rect(4,y,width-85,32),('On: ' if self.settings[key] else 'Off: ')+text,widgets.manager,container=scroll)
            self.controls[button]=(key,text);y+=40
        share=gui.elements.UIButton(pg.Rect(4,y,width-85,30),'Share link: available when publishing is connected',widgets.manager,container=scroll);share.disable();y+=40
        scroll.set_scrollable_area_dimensions((width-80,y+5))
        self.submit=gui.elements.UIButton(pg.Rect(12,body_height-82,155,34),'Update' if self.settings.get('publication_id') else 'Publish',widgets.manager,container=self.window)
        self.cancel=gui.elements.UIButton(pg.Rect(178,body_height-82,105,34),'Cancel',widgets.manager,container=self.window)
        self.result=gui.elements.UILabel(pg.Rect(12,body_height-43,width-75,27),'Saves preferences locally only.',widgets.manager,container=self.window)

    def close(self):self.window.kill();self.closed=True
    def process(self,event):
        gui=self.gui;pg=self.pg
        if event.type==pg.QUIT:self.close();self.editor.close();return True
        if event.type==pg.KEYDOWN and event.key==pg.K_ESCAPE:self.close();return True
        if event.type==gui.UI_WINDOW_CLOSE and event.ui_element==self.window:self.close();return True
        if event.type==gui.UI_BUTTON_PRESSED:
            if event.ui_element in self.controls:
                key,text=self.controls[event.ui_element];self.settings[key]=not self.settings[key];event.ui_element.set_text(('On: ' if self.settings[key] else 'Off: ')+text)
            elif event.ui_element==self.cancel:self.close()
            elif event.ui_element==self.submit:
                try:
                    self.settings.update(title=self.title.get_text(),description=self.description.get_text(),visibility=self.visibility.selected_option)
                    library.save_publication(self.root,self.settings)
                    self.result.set_text('Draft saved. Publishing is not connected yet.')
                    self.editor.status='Publishing preferences saved locally; nothing uploaded.'
                except (ValueError,OSError) as error:self.result.set_text(str(error))
        return True
