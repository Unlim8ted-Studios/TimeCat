"""Keyboard/mouse title screens and local checkpoint saves."""

from engine.render.display import set_mode
import json
import os
from pathlib import Path
import time


def profile_path():
    from engine.content.files import user_root
    return Path(os.environ.get("ASCIICAT_PROFILE",str(user_root()/"profile.json")))


def read_profile():
    try:
        path=profile_path()
        legacy=Path.home()/".asciicat/profile.json"
        if not path.exists() and legacy.exists() and not os.environ.get("ASCIICAT_PROFILE"):path=legacy
        data=json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data,dict):raise ValueError("Invalid profile")
    except (OSError,ValueError):data={}
    if not isinstance(data.get("settings"),dict):data["settings"]={}
    if not isinstance(data.get("saves"),dict):data["saves"]={}
    data["saves"]={key:value for key,value in data["saves"].items() if key in ("1","2","3") and isinstance(value,dict)}
    return data


def write_profile(data):
    path=profile_path();path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data,indent=2),encoding="utf-8")
    temporary.replace(path)


class TitleMenu:
    def __init__(self,terminal=False,profile=None):
        self.terminal=terminal
        self.profile=read_profile() if profile is None else profile
        self.page="title";self.index=0;self.message="";self.result=None;self.done=False
        from engine.content.levels import read_document
        from engine.content.files import ROOT
        self.checkpoint_names={level['id']:level['name'] for level in read_document(ROOT/'content/levels')['levels']}
        self.settings=self.profile.setdefault("settings",{})
        self.settings.setdefault("fps",60)
        self.settings.setdefault("text_speed",42)
        self.settings.setdefault("reduced_motion",False)
        self.settings.setdefault("gpu",True)
        if not isinstance(self.settings['gpu'],bool):self.settings['gpu']=True
        if self.settings["fps"] not in (25,30,60):self.settings["fps"]=60
        if self.settings["text_speed"] not in (24,42,72):self.settings["text_speed"]=42

    def entries(self):
        if self.page=="settings":return ["Frame limit: "+str(self.settings["fps"]),"Dialogue speed: "+str(self.settings["text_speed"]),"Reduced motion: "+("On" if self.settings["reduced_motion"] else "Off"),"GPU rendering: "+("On (automatic)" if self.settings['gpu'] else "Off"),"Back"]
        if self.page=="saves":return ["Slot "+str(i)+": "+self.checkpoint_names.get(self.profile["saves"].get(str(i),{}).get("section"),self.profile["saves"].get(str(i),{}).get("label","Empty")) for i in range(1,4)]+["Back"]
        return ["Start","Saves","Settings","Level editor" if not self.terminal else "Level editor (graphical only)","Quit"]

    def key(self,key):
        if key in ("up","w"):self.index=(self.index-1)%len(self.entries())
        elif key in ("down","s"):self.index=(self.index+1)%len(self.entries())
        elif key in ("escape","x"):
            if self.page=="title":self.done=True
            else:self.page="title";self.index=0
        elif self.page=="settings" and key in ("left","right","a","d","enter","space"):
            direction=-1 if key in ("left","a") else 1
            if self.index==0:
                values=[25,30,60];self.settings["fps"]=values[(values.index(self.settings["fps"])+direction)%len(values)]
            elif self.index==1:
                values=[24,42,72];self.settings["text_speed"]=values[(values.index(self.settings["text_speed"])+direction)%len(values)]
            elif self.index==2:self.settings["reduced_motion"]=not self.settings["reduced_motion"]
            elif self.index==3:self.settings['gpu']=not self.settings['gpu']
            else:self.page="title";self.index=0
        elif key in ("enter","space"):
            if self.page=="saves":
                if self.index==3:self.page="title";self.index=0
                else:
                    slot=str(self.index+1);saved=self.profile["saves"].get(slot)
                    if saved:self.result={"slot":slot,"saved":saved,"settings":dict(self.settings)};self.done=True
                    else:self.result={"slot":slot,"saved":None,"settings":dict(self.settings)};self.done=True
            elif self.index==0:self.result={"slot":"1","saved":None,"settings":dict(self.settings)};self.done=True
            elif self.index==1:self.page="saves";self.index=0
            elif self.index==2:self.page="settings";self.index=0
            elif self.index==3 and not self.terminal:self.result={"action":"editor","settings":dict(self.settings)};self.done=True
            elif self.index==4:self.done=True



def configure_game(game,choice):
    if choice is None:return
    game.save_slot=choice["slot"];game.preferences=choice["settings"]
    saved=choice.get("saved")
    if saved and saved.get("section"):
        game.story_iteration = saved.get("iteration", 1)
        game.loop_message = saved.get("loop_message")
        game.warning_seen = saved.get("warning_seen", False)
        game.rat_encounters = saved.get("rat_encounters", [])
        game.finale_progress = saved.get("finale_progress", {})
        if game.story_iteration == 2:
            from editor.level_data import read_document
            from story_chase import second_iteration_document
            from levels.level2 import enter
            enter(game, document=second_iteration_document(read_document()))
        else:
            game.start_scene("dungeon")
        game.dungeon.preview_level(game,saved["section"])
        if game.dungeon.timeline!=saved.get("timeline","moss"):
            game.dungeon.puzzles.reset_level(game.dungeon.active_data, saved.get("timeline", "moss"))
    game._last_saved_checkpoint=None


def autosave_checkpoint(game):
    if not hasattr(game,"save_slot") or game.controls_locked or game.recovery is not None:return
    scene=game.dungeon
    if scene:
        data=scene.active_data
        checkpoint={"section":data["id"],"timeline":scene.timeline,"label":data["name"], "iteration":getattr(game,"story_iteration",1), "loop_message":getattr(game,"loop_message",None), "warning_seen":getattr(game,"warning_seen",False), "rat_encounters":getattr(game,"rat_encounters",[]), "finale_progress":getattr(game,"finale_progress",{})}
    else:checkpoint={"section":None,"timeline":"moss","label":"House and forest"}
    key=(checkpoint["section"],checkpoint["timeline"],checkpoint.get("iteration",1))
    if getattr(game,"_last_saved_checkpoint",None)==key:return
    profile=read_profile();profile["settings"]=game.preferences;profile["saves"][game.save_slot]=checkpoint
    try:write_profile(profile);game._last_saved_checkpoint=key
    except OSError:pass


def terminal_title(keyboard):
    import sys
    menu=TitleMenu()
    previous=set();last=""
    while not menu.done:
        keyboard.update()
        keys=set(getattr(keyboard,"pressed_keys",()))
        for key in keys:menu.key(key)
        rows=["", "             TimeCat", "", "             "+menu.page.upper(),""]
        rows += [("          > " if i==menu.index else "            ")+entry for i,entry in enumerate(menu.entries())]
        rows += ["", "       W/S or arrows: select | Enter: confirm", "       A/D: change setting | Esc: back", "", "       Saves resume at the chamber checkpoint."]
        frame="\x1b[H"+"\r\n".join(line.ljust(72) for line in rows)
        if frame!=last:sys.stdout.write(frame+"\x1b[J");sys.stdout.flush();last=frame
        time.sleep(.016)
    write_profile(menu.profile)
    return menu.result


def pygame_title(pygame,screen):
    menu=TitleMenu();clock=pygame.time.Clock();rects=[]
    font=pygame.font.Font(None,30);large=pygame.font.Font(None,72);small=pygame.font.Font(None,22)
    while not menu.done:
        for event in pygame.event.get():
            if event.type==pygame.QUIT:menu.done=True
            elif event.type==pygame.VIDEORESIZE:screen=set_mode(pygame,(max(640,event.w),max(360,event.h)),pygame.RESIZABLE)
            elif event.type==pygame.MOUSEMOTION:
                for i,rect in enumerate(rects):
                    if rect.collidepoint(event.pos):menu.index=i
            elif event.type==pygame.MOUSEBUTTONDOWN and event.button==1:
                for i,rect in enumerate(rects):
                    if rect.collidepoint(event.pos):menu.index=i;menu.key("enter");break
            elif event.type==pygame.KEYDOWN:
                key={pygame.K_RETURN:"enter",pygame.K_KP_ENTER:"enter",pygame.K_SPACE:"space",pygame.K_UP:"up",pygame.K_DOWN:"down",pygame.K_LEFT:"left",pygame.K_RIGHT:"right",pygame.K_ESCAPE:"escape"}.get(event.key,pygame.key.name(event.key))
                menu.key(key)
        screen.fill((12,23,25));w,h=screen.get_size()
        # Warm window light against a quiet laboratory silhouette.
        for i in range(12):pygame.draw.rect(screen,(17+i*2,31+i*2,31+i),(w//2-210+i*8,0,420-i*16,h))
        screen.blit(large.render("TimeCat",True,(244,218,155)),(w//2-140,max(15,h//2-200)))
        title=small.render(menu.page.upper(),True,(166,198,185));screen.blit(title,(w//2-title.get_width()//2,h//2-115))
        rects=[]
        for i,entry in enumerate(menu.entries()):
            rect=pygame.Rect(w//2-200,h//2-80+i*45,400,38);rects.append(rect)
            selected=i==menu.index;pygame.draw.rect(screen,(92,106,74) if selected else (23,39,39),rect,border_radius=5)
            color=(249,236,198) if selected else (197,218,207)
            label=font.render(entry,True,color);screen.blit(label,(rect.x+15,rect.y+8))
        label=small.render("Arrows / W,S: select   Enter: confirm   Esc: back",True,(173,193,180));screen.blit(label,(w//2-label.get_width()//2,h-42))
        pygame.display.flip();clock.tick(60)
    write_profile(menu.profile)
    from engine.render.display import status
    if status()['enabled']!=menu.settings['gpu']:set_mode(pygame,screen.get_size(),gpu=menu.settings['gpu'])
    return menu.result
