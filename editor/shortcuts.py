"""Latch destructive clipboard shortcuts until their physical key is released."""
class ClipboardKeys:
    def __init__(self):self.down=set()

    def accept(self,pg,event):
        if event.type==getattr(pg,'WINDOWFOCUSLOST',-1):self.down.clear()
        if event.type==pg.KEYUP:self.down.discard(event.key)
        if event.type!=pg.KEYDOWN:return True
        if event.key not in (pg.K_c,pg.K_v,pg.K_d) or not event.mod&pg.KMOD_CTRL:return True
        repeated=event.key in self.down or bool(getattr(event,'repeat',False))
        self.down.add(event.key)
        return not repeated
