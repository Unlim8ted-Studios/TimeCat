"""Level-to-shared-behavior ownership, pointing at the real editable definitions."""
from content.files import read


def sources(level,directory):
    identifier=level['id'];definitions=[]
    if identifier=='rat_chase_6':definitions=[('_story_chase.timecat','ChaseStory.cinematic'),('_story_chase.timecat','ChaseStory.begin_fall'),('_story_chase.timecat','ChaseStory.camera'),('_story_chase.timecat','ChaseStory.draw_stage'),('_story_chase.timecat','ChaseStory.restart_iteration')]
    elif identifier.startswith('rat_chase_'):definitions=[('_story_chase.timecat','ChaseStory.update'),('_story_chase.timecat','ChaseStory.pursue'),('_story_chase.timecat','ChaseStory.timeline_changed')]
    elif identifier=='origin':definitions=[('level1.timecat','HouseWake.update'),('level1.timecat','GroundCollapse.update'),('level1.timecat','EruptionSequence.update'),('level1.timecat','update_camera')]
    elif identifier in ('dungeon_intro','loop_dungeon_intro'):definitions=[('level2.timecat','DungeonArrival.update'),('level2.timecat','ButtonEating.update_button_eating'),('level2.timecat','start_rat_introduction'),('level2.timecat','IntroLevel.update_intro')]
    elif identifier=='archive':definitions=[('level7.timecat','ArchiveLevel.update_archive'),('level7.timecat','start_rat_return')]
    elif identifier=='boss':definitions=[('level8.timecat','SpiderBossEncounter.update'),('level8.timecat','SpiderBossEncounter.update_camera')]
    elif identifier=='final_boss':definitions=[('level14.timecat','RatBetrayal.update'),('level14.timecat','RatBetrayal.update_camera'),('level14.timecat','RatBetrayal.draw_stage')]
    elif identifier in ('restoration','loop_restoration','independent_lab_1'):definitions=[('_story_distrust.timecat','DistrustStory.update'),('_story_distrust.timecat','DistrustStory.camera'),('_story_distrust.timecat','DistrustStory.draw')]
    elif identifier.startswith('independent_lab_'):definitions=[('_story_distrust.timecat','DistrustStory.update_encounters'),('_story_distrust.timecat','DistrustStory.talk')]
    elif identifier in ('interference','temporal_core'):definitions=[('_story_finale.timecat','FinaleStory.update'),('_story_finale.timecat','FinaleStory.update_fight'),('_story_finale.timecat','ProtectionFight.step'),('_story_finale.timecat','FinaleStory.camera')]
    elif identifier=='surveillance':definitions=[('_story_finale.timecat','FinaleStory.update'),('_story_finale.timecat','FinaleStory.update_room'),('_story_finale.timecat','FinaleStory.apply_restoration'),('_story_finale.timecat','FinaleStory.camera')]
    result=[]
    for filename,group in definitions:
        path=directory/filename
        if not path.exists():continue
        data=read(path)
        implementation=data.get('logic',{});cutscene=None
        for node in data.get('graph',{}).get('nodes',[]):
            if node.get('op')=='cutscene.definition' and group in node['implementation'].get('groups',{}):
                implementation=node['implementation'];cutscene=node['id'];break
        if group in implementation.get('groups',{}):result.append({'path':str(path),'module':data['module'],'kind':data['kind'],'id':data.get('level',{}).get('id',data['module']),'group':group,'root':implementation['groups'][group],'cutscene':cutscene})
    return result
