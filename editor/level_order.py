"""Explicit campaign ordering without renaming modules or story identities."""
from engine.content.files import read_with_revision,write


def save_order(root,paths):
    target=root/'content/project.timecat'
    document,revision=read_with_revision(target)
    document['level_order']=[path.name for path in paths]
    write(target,document,revision)


class LevelOrder:
    def __init__(self,ui):
        self.ui=ui;editor=ui.editor;pg=ui.pg;gui=ui.gui
        self.sections=list(editor.spatial.sections(force=True));self.index=next((i for i,(p,l) in enumerate(self.sections) if p.resolve()==editor.project.path.resolve()),0)
        w,h=editor.screen.get_size();width=min(650,w-60);height=min(650,h-60)
        ui.close();ui.modal=gui.elements.UIWindow(pg.Rect((w-width)//2,(h-height)//2,width,height),ui.manager,window_display_title='Campaign level order')
        ui.modal.set_blocking(True);self.window=ui.modal
        gui.elements.UILabel(pg.Rect(12,7,width-50,25),'Reorder rooms here. Their map positions and story IDs stay intact.',ui.manager,container=self.window)
        self.listing=gui.elements.UISelectionList(pg.Rect(12,40,width-50,height-165),[],ui.manager,container=self.window)
        up=gui.elements.UIButton(pg.Rect(12,height-114,100,28),'Move up',ui.manager,container=self.window)
        down=gui.elements.UIButton(pg.Rect(120,height-114,110,28),'Move down',ui.manager,container=self.window)
        apply=gui.elements.UIButton(pg.Rect(width-180,height-114,130,28),'Apply order',ui.manager,container=self.window)
        ui.modal_actions[up]=lambda:self.move(-1);ui.modal_actions[down]=lambda:self.move(1);ui.modal_actions[apply]=self.apply
        self.refresh()

    def refresh(self):
        self.labels=[f"{i+1}. {level['name']}  [{level['id']}]" for i,(path,level) in enumerate(self.sections)]
        self.listing.set_item_list(self.labels)
        for i,item in enumerate(self.listing.item_list):
            if i==self.index:
                item['selected']=True
                if item.get('button_element'):item['button_element'].select()

    def move(self,delta):
        target=max(0,min(len(self.sections)-1,self.index+delta))
        self.sections[self.index],self.sections[target]=self.sections[target],self.sections[self.index]
        self.index=target;self.refresh()

    def process(self,event):
        if not self.window.alive():return False
        if event.type==self.ui.gui.UI_SELECTION_LIST_NEW_SELECTION and event.ui_element==self.listing:
            self.index=self.labels.index(event.text);return True
        return False

    def apply(self):
        editor=self.ui.editor
        save_order(editor.project.root,[path for path,level in self.sections])
        editor.spatial._section_check=0;editor.spatial.sections(force=True)
        self.ui.close();self.ui.refresh_panels(force=True)
        editor.status='Saved campaign order. Use Level settings to rename a room.'
