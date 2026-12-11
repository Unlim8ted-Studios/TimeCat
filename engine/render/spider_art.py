"""Native execution of the authored spider leg drawing operations."""
import math


class SpiderArt:
    """Accelerate the intrinsic draw loop; retain editable authored graphs."""
    @staticmethod
    def draw_legs_native(actor,metal,past,mutated,shell,canvas,game=None):
        metal=tuple(max(0,min(255,round(c))) for c in metal[:3])
        for index,health in enumerate(actor.encounter.leg_health):
            hip,knee,foot=actor.leg_points(index)
            if shell:
                foot=(actor.center_x+(index-3.5)*2,actor.center_y-7)
                knee=(actor.center_x+(-12 if index<4 else 12),actor.center_y+7-(index%4)*3)
            if health<=0:
                canvas.line(*hip,hip[0]+(knee[0]-hip[0])*.3,hip[1]-5,(120,74,48),1)
                if mutated:
                    for vine in range(3):
                        canvas.line(*hip,hip[0]+math.sin(actor.encounter.time+vine)*8,hip[1]-9-vine*3,(75,115,54),1)
                continue
            width=.65 if past else 1.1
            for a,b in ((hip,knee),(knee,foot)):
                dx,dy=b[0]-a[0],b[1]-a[1];length=max(.01,math.hypot(dx,dy));nx=-dy/length*width;ny=dx/length*width
                canvas.polygon([(a[0]+nx,a[1]+ny),(b[0]+nx,b[1]+ny),(b[0]-nx,b[1]-ny),(a[0]-nx,a[1]-ny)],metal)
                canvas.line(a[0]+nx,a[1]+ny,b[0]+nx,b[1]+ny,(153,165,157),.7)
            canvas.circle(*knee,2.2,(37,47,54),1)
            canvas.line(*hip,*knee,(170,176,154),.6)
            if past and not shell:
                weak=actor.weak_point(index)
                color=(255,239,184) if actor.encounter.leg_flash[index]>0 else (247,150,66)
                canvas.circle(*weak,2,color,1)
                canvas.line(weak[0]-2,weak[1],weak[0]+2,weak[1],(255,212,109),1)
            elif mutated:canvas.line(*knee,*foot,(88,133,60),.8)

    _graph_native_callbacks={'draw_legs':draw_legs_native.__func__}
