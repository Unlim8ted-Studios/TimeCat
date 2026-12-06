"""Level-to-shared-behavior ownership, pointing at the real editable definitions."""
from engine.content.files import read


def sources(level,directory):
    identifier=level['id'];definitions=[]
    if identifier=='rat_chase_6':definitions=[('level20.timecat','ChaseStory.cinematic'),('level20.timecat','ChaseStory.begin_fall'),('level20.timecat','ChaseStory.camera'),('level20.timecat','ChaseStory.draw_stage'),('level20.timecat','ChaseStory.restart_iteration')]
    elif identifier.startswith('rat_chase_'):definitions=[('level20.timecat','ChaseStory.update'),('level20.timecat','ChaseStory.pursue'),('level20.timecat','ChaseStory.timeline_changed')]
    elif identifier=='origin':definitions=[('level1.timecat','HouseWake.update'),('level1.timecat','GroundCollapse.update'),('level1.timecat','EruptionSequence.update'),('level1.timecat','update_camera')]
    elif identifier in ('dungeon_intro','loop_dungeon_intro'):definitions=[('level2.timecat','DungeonArrival.update'),('level2.timecat','ButtonEating.update_button_eating'),('level2.timecat','start_rat_introduction'),('level2.timecat','IntroLevel.update_intro')]
    elif identifier=='archive':definitions=[('level7.timecat','ArchiveLevel.update_archive'),('level7.timecat','start_rat_return')]
    elif identifier=='boss':definitions=[('level8.timecat','SpiderBossEncounter.update'),('level8.timecat','SpiderBossEncounter.update_camera')]
    elif identifier=='final_boss':definitions=[('level14.timecat','RatBetrayal.update'),('level14.timecat','RatBetrayal.update_camera'),('level14.timecat','RatBetrayal.draw_stage')]
    elif identifier in ('restoration','loop_restoration','independent_lab_1'):definitions=[('level24.timecat','DistrustStory.update'),('level24.timecat','DistrustStory.camera'),('level24.timecat','DistrustStory.draw')]
    elif identifier.startswith('independent_lab_'):definitions=[('level24.timecat','DistrustStory.update_encounters'),('level24.timecat','DistrustStory.talk')]
    elif identifier in ('interference','temporal_core'):definitions=[('level38.timecat','FinaleStory.update'),('level38.timecat','FinaleStory.update_fight'),('level38.timecat','ProtectionFight.step'),('level38.timecat','FinaleStory.camera')]
    elif identifier=='surveillance':definitions=[('level38.timecat','FinaleStory.update'),('level38.timecat','FinaleStory.update_room'),('level38.timecat','FinaleStory.apply_restoration'),('level38.timecat','FinaleStory.camera')]
    result=[]
    for filename,group in definitions:
        path=directory/filename
        if not path.exists():continue
        data=read(path)
        owner,_,method=group.partition('.')
        if owner in data.get('classes',{}) and method in data['classes'][owner]['graphs']:
            result.append({'path':str(path),'module':data['module'],'kind':data['kind'],'id':data['level']['id'],'group':group,'method':method,'class':owner})
            continue
        if group in data.get('functions',{}):
            result.append({'path':str(path),'module':data['module'],'kind':data['kind'],'id':data['level']['id'],'group':group,'function':group})
            continue
        implementation=data.get('logic',{});cutscene=None;module=data['module']
        for node in data.get('graph',{}).get('nodes',[]):
            if node.get('op')=='cutscene.definition' and node['implementation'].get('blueprint'):
                definition=node['implementation'];owner,_,method=group.partition('.')
                if owner==definition['id'] and method in definition['graphs']:
                    result.append({'path':str(path),'module':node.get('export_module',module),'kind':data['kind'],'id':data['level']['id'],'group':group,'method':method,'cutscene':node['id']})
                    break
            if node.get('op')=='cutscene.definition' and group in node['implementation'].get('groups',{}):
                implementation=node['implementation'];cutscene=node['id'];module=node.get('export_module',module);break
        if group in implementation.get('groups',{}):result.append({'path':str(path),'module':module,'kind':data['kind'],'id':data.get('level',{}).get('id',data['module']),'group':group,'root':implementation['groups'][group],'cutscene':cutscene})
    return result
