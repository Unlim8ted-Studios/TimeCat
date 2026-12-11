"""Desktop HTML export options, with browser downloads for live edits."""
from pathlib import Path
import subprocess
import sys


def open_dialog(widgets):
    from engine.web import enabled,host
    if enabled():host().commands.push('export');return
    widgets.flush_fields(strict=True)
    widgets.close();pg=widgets.pg;gui=widgets.gui
    width=min(590,widgets.editor.screen.get_width()-40);height=290
    rect=pg.Rect(0,0,width,height);rect.center=widgets.editor.screen.get_rect().center
    widgets.modal=gui.elements.UIWindow(rect,widgets.manager,window_display_title='Export HTML')
    widgets.modal.set_blocking(True)
    gui.elements.UILabel(pg.Rect(12,8,width-50,25),'Single HTML file · browser runtime loads online',widgets.manager,container=widgets.modal)
    gui.elements.UILabel(pg.Rect(12,40,width-50,25),'Output file',widgets.manager,container=widgets.modal)
    output=gui.elements.UITextEntryLine(pg.Rect(12,68,width-50,32),widgets.manager,container=widgets.modal)
    output.set_text(str(widgets.editor.project.root/'dist/TimeCat.html'))
    gui.elements.UITextBox('Developer includes the editor and downloads for changed levels.<br>Playtester includes demo notices and local diagnostics; Firebase is optional.',pg.Rect(12,109,width-50,70),widgets.manager,container=widgets.modal)
    def export(mode):
        widgets.flush_fields(strict=True)
        for project in widgets.editor.projects.values():
            if project.dirty:project.save()
        destination=Path(output.get_text()).expanduser().resolve()
        if destination.suffix.lower()!='.html':raise ValueError('Choose an .html output filename')
        root=widgets.editor.project.root
        log_path=root/'.timecat/html-export.log';log_path.parent.mkdir(parents=True,exist_ok=True)
        command=[sys.executable,'-m','compiler','--target','html','--output',str(destination),'--project',str(root)]
        if mode:command.append(mode)
        with log_path.open('w',encoding='utf-8') as log:
            options={'creationflags':subprocess.CREATE_NO_WINDOW} if sys.platform=='win32' else {}
            from engine.content.files import ENGINE_ROOT
            process=subprocess.Popen(command,cwd=ENGINE_ROOT,stdout=log,stderr=subprocess.STDOUT,**options)
        widgets._html_export_process=process;widgets._html_export_output=destination;widgets.close()
        widgets.editor.status='Exporting HTML; progress: '+str(log_path)
    for i,(label,mode) in enumerate((('Demo',''),('Developer','--dev'),('Playtester','--playtest'))):
        button=gui.elements.UIButton(pg.Rect(12+i*(width-50)//3,188,(width-65)//3,34),label,widgets.manager,container=widgets.modal)
        widgets.modal_actions[button]=lambda mode=mode:export(mode)


def poll(widgets):
    process=getattr(widgets,'_html_export_process',None)
    if process is not None and process.poll() is not None:
        widgets.editor.status=('HTML exported: '+str(widgets._html_export_output)) if process.returncode==0 else 'HTML export failed; see .timecat/html-export.log'
        widgets._html_export_process=None
