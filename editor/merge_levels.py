"""Reviewable world-map level merges with validated graphs and reversible backups."""
import copy
import json
from pathlib import Path
import sys
import uuid
from engine.content.files import read,read_with_revision,write


def build_merge(documents,primary,name=None):
    from engine.content.levels import placement_graph
    from engine.content.graph import validate
    from engine.level_regions import refresh_outline
    if len(documents)<2:raise ValueError('Select at least two levels in the world map')
    for path,document in documents.items():
        if document.get('kind')!='level':raise ValueError('Only level documents can be merged')
        scripted=any(document.get(key) for key in ('functions','classes','libraries','constant_exports','logic','official_module'))
        scripted=scripted or any(node.get('op')=='cutscene.definition' or node.get('export_module') for node in document.get('graph',{}).get('nodes',[]))
        if scripted:raise ValueError(document['level']['name']+' has story/module scripts. This merge would change their lifecycle; merge ordinary puzzle levels instead.')
    merged=copy.deepcopy(documents[primary]);level=merged['level'];graph=merged.setdefault('graph',{'nodes':[],'links':[]})
    objects={r['id'] for r in level['objects']};names={r.get('name') for r in level['objects'] if r.get('name')}
    nodes={n['id'] for n in graph.get('nodes',[])}
    checkpoints=[]
    for path,document in documents.items():
        if path==primary:continue
        source=copy.deepcopy(document);other=source['level'];prefix=other['id']+'__'
        for record in other['objects']:
            if record['id'] in objects:raise ValueError('Duplicate object ID: '+record['id'])
            if record.get('name') in names:raise ValueError('Duplicate object name: '+record['name'])
            objects.add(record['id'])
            if record.get('name'):names.add(record['name'])
            level['objects'].append(record)
        for key,value in other.get('refs',{}).items():
            if key in level.get('refs',{}) and level['refs'][key]!=value:raise ValueError('Conflicting level reference: '+key)
            level.setdefault('refs',{})[key]=value
        level['signals']=list(dict.fromkeys(level.get('signals',[])+other.get('signals',[])))
        source_graph=source.get('graph',{'nodes':[],'links':[]})
        # Entity identities stay stable; only colliding local graph node IDs move.
        remap={n['id']:(prefix+n['id'] if n['id'] in nodes and n.get('op')!='entity.instance' else n['id']) for n in source_graph.get('nodes',[])}
        variables={key:prefix+key for key in source_graph.get('variables',{})}
        functions={key:prefix+key for key in source_graph.get('functions',{})}
        def references(value):
            if isinstance(value,dict):
                if value.get('op') in ('variable.get','variable.set') and value.get('inputs',{}).get('name') in variables:value['inputs']['name']=variables[value['inputs']['name']]
                if value.get('op') in ('function.call','function.delegate') and value.get('inputs',{}).get('name') in functions:value['inputs']['name']=functions[value['inputs']['name']]
                for v in value.values():references(v)
            elif isinstance(value,list):
                for v in value:references(v)
        references(source_graph)
        shift=max((n.get('editor',{}).get('x',0) for n in graph.get('nodes',[])),default=0)+400
        for node in source_graph.get('nodes',[]):
            node['id']=remap[node['id']];nodes.add(node['id'])
            node.setdefault('editor',{})['x']=node.get('editor',{}).get('x',0)+shift
            graph.setdefault('nodes',[]).append(node)
        for link in source_graph.get('links',[]):
            link['from'][0]=remap.get(link['from'][0],link['from'][0]);link['to'][0]=remap.get(link['to'][0],link['to'][0]);graph.setdefault('links',[]).append(link)
        graph.setdefault('variables',{}).update({variables[k]:v for k,v in source_graph.get('variables',{}).items()})
        graph.setdefault('functions',{}).update({functions[k]:v for k,v in source_graph.get('functions',{}).items()})
        checkpoints.extend(other.get('merged_checkpoints',[]))
        checkpoints.append({'id':other['id'],'name':other['name'],'position':other['checkpoint']})
    level['name']=name.strip() if name and name.strip() else level['name']
    level['left']=min(d['level']['left'] for d in documents.values());level['right']=max(d['level']['right'] for d in documents.values())
    level['floor']=min(d['level']['floor'] for d in documents.values())
    level['auto_bounds']=True;refresh_outline(level)
    level.setdefault('merged_checkpoints',[]).extend(checkpoints)
    merged['graph']=placement_graph(level,graph);validate(merged['graph'])
    return merged


def check_external_references(root,documents,primary):
    removed={d['level']['id']:d['level']['name'] for path,d in documents.items() if path!=primary}
    def mentions(value):
        if isinstance(value,str):return value if value in removed else None
        if isinstance(value,dict):
            for key,item in value.items():
                found=mentions(key) or mentions(item)
                if found:return found
        elif isinstance(value,list):
            for item in value:
                found=mentions(item)
                if found:return found
        return None
    from engine.content.levels import level_files
    selected={Path(p).resolve() for p in documents}
    for path in level_files(Path(root)/'content/levels'):
        if path.resolve() in selected:continue
        other=read(path);found=mentions(other)
        if found:raise ValueError(removed[found]+' is referenced by '+other['level']['name']+'. Keep '+removed[found]+' as the destination level.')


def commit_merge(root,documents,primary,merged,expected_revisions=None):
    """Write only after review; archive source documents and retain undo data."""
    root=Path(root);primary=Path(primary)
    check_external_references(root,documents,primary)
    project_path=root/'content/project.timecat';project,project_revision=read_with_revision(project_path)
    before_project=copy.deepcopy(project)
    before={}
    for path in documents:
        document,stamp=read_with_revision(path)
        if expected_revisions is not None and stamp!=expected_revisions[path]:raise FileExistsError(str(path.name)+' changed while the merge dialog was open; reopen it')
        before[Path(path)]=document
    source_ids={d['level']['id'] for path,d in documents.items() if path!=primary}
    target_id=merged['level']['id'];target_module=merged.get('module','levels.'+primary.stem)
    aliases=project.setdefault('level_aliases',{})
    for key,value in list(aliases.items()):
        if value in source_ids:aliases[key]=target_id
    for source in source_ids:aliases[source]=target_id
    module_aliases=project.setdefault('level_module_aliases',{})
    removed={path.name for path in documents if path!=primary}
    for path,document in documents.items():
        if path!=primary:module_aliases[document.get('module','levels.'+path.stem)]=target_module
    from engine.content.levels import level_files
    project['level_order']=[path.name for path in level_files(root/'content/levels') if path.name not in removed]
    backup=root/'.timecat/merge_backups'/uuid.uuid4().hex;backup.mkdir(parents=True)
    for path,document in before.items():write(backup/path.name,document)
    write(backup/'project.timecat',before_project)
    # Keep in-memory drafts too, so no edited graph is lost in the merge.
    for path,document in documents.items():write(backup/('draft_'+path.name),document)
    try:
        write(primary,merged)
        write(project_path,project,project_revision)
        for path in documents:
            if path!=primary:path.unlink()
    except Exception:
        for path,document in before.items():write(path,document)
        write(project_path,before_project)
        raise
    return {'root':root,'before':copy.deepcopy(documents),'disk_before':before,'before_project':before_project,'primary':primary,'after':copy.deepcopy(merged),'after_project':project,'backup':backup,'undone':False}


def refresh_editor(editor,transaction,target):
    paths=set(transaction['before'])
    for path in paths:editor.projects.pop(path.resolve(),None)
    editor.stack=[entry for entry in editor.stack if entry[0].path not in paths]
    for name,module in list(sys.modules.items()):
        if getattr(module,'__timecat__',None) and Path(module.__timecat__) in paths:sys.modules.pop(name,None)
    editor.spatial._section_cache={};editor.spatial._section_check=0;editor.spatial._map_group_history=None
    editor.spatial.map_selection={target.resolve()}
    editor.open_path(target);editor.spatial.sections(force=True)
    if editor.ui:editor.ui.refresh_panels(force=True)


def undo_merge(editor):
    transaction=getattr(editor,'_last_level_merge',None)
    if not transaction or transaction['undone']:editor.status='No level merge to undo';return
    if any(p.dirty for p in editor.projects.values() if p.path in transaction['before']):raise ValueError('Save or undo level edits before restoring the merge')
    if read(transaction['primary'])!=transaction['after']:raise ValueError('Merged file changed; originals are available in '+str(transaction['backup']))
    for path,document in transaction['before'].items():write(path,document)
    write(transaction['root']/'content/project.timecat',transaction['before_project'])
    transaction['undone']=True;refresh_editor(editor,transaction,transaction['primary'])
    editor.status='Level merge undone'


class MergeLevels:
    def __init__(self,ui):
        editor=ui.editor;selected=editor.spatial.map_selection
        paths=[path for path,level in editor.spatial.sections() if path.resolve() in selected]
        if len(paths)<2:editor.status='Select two or more levels in the world map, then choose Merge selected levels';return
        self.ui=ui;self.documents={};self.revisions={}
        for path in paths:
            disk,stamp=read_with_revision(path);self.revisions[path]=stamp
            project=editor.projects.get(path.resolve())
            if project:
                project.materialize()
                if project.revision!=stamp:
                    editor.status=path.name+' changed externally. Save/reload it before merging.';return
                self.documents[path]=copy.deepcopy(project.data)
            else:self.documents[path]=disk
        primary=next((p for p in paths if p.resolve()==editor.project.path.resolve()),paths[0])
        ui.close();pg=ui.pg;gui=ui.gui;w,h=editor.screen.get_size();width=min(650,w-50);height=min(450,h-50)
        ui.modal=gui.elements.UIWindow(pg.Rect((w-width)//2,(h-height)//2,width,height),ui.manager,window_display_title='Merge selected levels');ui.modal.set_blocking(True)
        self.choices={self.documents[p]['level']['name']+' ('+p.stem+')':p for p in paths}
        selected=next(label for label,p in self.choices.items() if p==primary)
        gui.elements.UILabel(pg.Rect(12,8,width-50,28),'Keep this level file, identity and checkpoint:',ui.manager,container=ui.modal)
        self.destination=gui.elements.UIDropDownMenu(list(self.choices),selected,pg.Rect(12,42,width-50,30),ui.manager,container=ui.modal)
        gui.elements.UILabel(pg.Rect(12,80,width-50,25),'Merged level name:',ui.manager,container=ui.modal)
        self.name=gui.elements.UITextEntryLine(pg.Rect(12,108,width-50,30),ui.manager,container=ui.modal);self.name.set_text(self.documents[primary]['level']['name'])
        count=sum(len(d['level']['objects']) for d in self.documents.values())
        gui.elements.UITextBox(f'{len(paths)} levels, {count} objects. Geometry stays in place. Wiring and node graphs are combined. Original files are backed up; removed checkpoint IDs redirect to the kept checkpoint.',pg.Rect(12,150,width-50,100),manager=ui.manager,container=ui.modal)
        self.message=gui.elements.UITextBox('',pg.Rect(12,258,width-50,60),manager=ui.manager,container=ui.modal)
        merge=gui.elements.UIButton(pg.Rect(12,height-85,160,32),'Merge levels',ui.manager,container=ui.modal)
        cancel=gui.elements.UIButton(pg.Rect(184,height-85,100,32),'Cancel',ui.manager,container=ui.modal)
        ui.modal_actions[merge]=self.apply;ui.modal_actions[cancel]=ui.close

    def apply(self):
        ui=self.ui;editor=ui.editor;primary=self.choices[self.destination.selected_option];primary=primary if isinstance(primary,Path) else Path(primary)
        try:
            merged=build_merge(self.documents,primary,self.name.get_text())
            from editor.level_data import validate_document
            from engine.content.levels import read_document
            document=read_document(editor.project.root/'content/levels')
            ids={d['level']['id'] for d in self.documents.values()}
            document['levels']=[level for level in document['levels'] if level['id'] not in ids]+[merged['level']]
            validate_document(document)
            transaction=commit_merge(editor.project.root,self.documents,primary,merged,self.revisions)
        except (ValueError,KeyError,OSError) as error:self.message.set_text(str(error));return
        editor._last_level_merge=transaction;ui.close();refresh_editor(editor,transaction,primary)
        editor.status='Merged levels; originals backed up. More tools: Undo level merge.'
