#version 330
#include "noise.glsl"
uniform float seed;
uniform vec3 wall_color;
uniform vec3 roof_color;
uniform vec4 uv_bounds;
uniform int object_count;
uniform vec4 objects[64];
uniform vec4 properties[64];
in vec2 uv;
out vec4 color;
float rounded(vec2 q,vec2 size,float r){vec2 d=abs(q)-size+r;return length(max(d,0.))+min(max(d.x,d.y),0.)-r;}
float cover(float d){return 1.-smooth_range(-.045,.11,d);}
float pigment(vec2 p){return fbm(p+vec2(seed),.22);}
void timber(inout vec3 c,vec2 p,vec2 center,vec2 size,vec3 base){
    vec2 q=p-center;
    float warp=(noise_at(p,.8,3)-.5)*.10;
    float d=rounded(q,size,.13)+warp;
    float grain=fbm(p*vec2(.25,3.),.65);
    float bevel=smooth_range(-.22,-.02,d);
    vec3 paint=base*(.78+grain*.42);
    paint+=vec3(13,15,7)*bevel*clamp(.5+q.y/max(size.y,.1)*.4-q.x/max(size.x,.1)*.25,0.,1.);
    c=mix(c,paint,cover(d));
}
void form(inout vec3 c,vec2 p,vec2 center,vec2 radius,vec3 base){
    vec2 q=(p-center)/radius;
    float edge=length(q);
    float volume=sqrt(max(0.,1.-dot(q,q)));
    float light=.55+.37*volume-.19*q.x+.16*q.y;
    float n=pigment(p*3.);
    vec3 paint=base*(light+(n-.5)*.21);
    paint+=vec3(15,17,9)*pow(max(0.,volume*.65-q.x*.4+q.y*.32),6.);
    c=mix(c,paint,cover((edge-1.)*min(radius.x,radius.y)+(n-.5)*.08));
}
void main(){
    vec2 p=mix(uv_bounds.xy,uv_bounds.zw,uv)*vec2(140,65);
    float n=pigment(p),fine=noise_at(p*vec2(1,3),2.,4);
    float roofline=64.-abs(p.x-64.)*.17+sin(p.x*.17)*.23;
    float body=cover(rounded(p-vec2(65,30),vec2(63,24),.5));
    float roof=cover(max(max(51.-p.y,p.y-roofline),abs(p.x-65.)-68.));
    float foundation=cover(rounded(p-vec2(65,6.2),vec2(67,2.2),.45));
    float mask=max(body,max(roof,foundation));
    if(mask<.001){color=vec4(0);return;}
    // Broad, softly blended masses and restrained green/umber pigment, like
    // the forest's tree shading. No flat cartoon outlines or grain overlay.
    vec3 plaster=mix(wall_color,vec3(98,110,77),.62);
    float patch=fbm(p*vec2(.7,1.3),.15);
    vec3 c=plaster*(.65+.48*patch)+(fine-.5)*3.;
    float low=exp(-max(0.,p.y-8.)*.16);
    c*=1.-low*.3;
    // Light has volume: soft window pools, cool corners, warm upper-left edges.
    for(int i=0;i<2;i++){
        vec2 center=vec2(i==0?36.:88.,32.);
        vec2 q=p-center;
        float halo=exp(-dot(q/vec2(15,19),q/vec2(15,19)))*.4;
        c=mix(c,vec3(156,149,91)*(0.85+n*.3),halo);
        vec2 shadow=q-vec2(.7,-.65);
        c*=1.-cover(rounded(shadow,vec2(10.2,11.4),.85))*.3;
        float frame=cover(rounded(q,vec2(10,11),.7));
        float glass=cover(rounded(q,vec2(8.2,9.3),.45));
        float volume=.65+.2*sqrt(max(0.,1.-pow(abs(q.x/11.),2.)))-q.x*.007;
        c=mix(c,vec3(49,65,47)*volume,frame);
        vec3 glow=mix(vec3(128,147,100),vec3(204,205,137),smooth_range(-10.,8.,q.y));
        glow*=.85+pigment(p*2.)*.26;
        c=mix(c,glow,glass);
        timber(c,p,center,vec2(.26,9.5),vec3(56,69,48));
        timber(c,p,center+vec2(0,-1),vec2(8.4,.28),vec3(58,72,48));
        timber(c,p,center-vec2(0,11.2),vec2(11,.45),vec3(84,90,56));
    }
    timber(c,p,vec2(4.5,30),vec2(2.1,24),vec3(55,68,46));
    timber(c,p,vec2(123,30),vec2(2.2,24),vec3(49,63,45));
    timber(c,p,vec2(64,50),vec2(62,1.7),vec3(57,72,48));
    // A thick weathered roof, irregular moss islands, broad light-facing planes.
    float row=floor(p.y/2.4);
    float seam=exp(-pow(mod(p.y+n*.2,2.4)/.20,2.));
    vec3 slate=mix(roof_color,vec3(42,65,48),.55)*(.67+n*.47)-seam*7.;
    slate+=vec3(10,16,8)*exp(-pow(abs((roofline-p.y-1.)/1.3),2.));
    float moss=smooth_range(.48,.73,fbm(p+vec2(row*7.,0),.45));
    slate=mix(slate,vec3(92,108,48)*(.7+n*.4),moss*.65);
    c=mix(c,slate,roof);
    // Painted floor with worn, gently curved boards and a soft wall contact shadow.
    vec3 floorpaint=vec3(76,81,48)*(.72+pigment(p*vec2(.3,2.))*.40);
    float board=exp(-pow(mod(p.y+sin(p.x*.19)*.05,1.25)/.09,2.));
    floorpaint*=1.-board*.22;
    c=mix(c,floorpaint,foundation);
    timber(c,p,vec2(65,8),vec2(64,.25),vec3(100,104,61));
    // Every furnishing comes from its live editor entity, not a painted backdrop.
    for(int i=0;i<64;i++){
        if(i>=object_count)break;
        vec4 o=objects[i];vec4 prop=properties[i];int kind=int(prop.x);
        float bottom=kind==11?prop.w:o.y-2.;
        float margin=kind==12?10.:1.;
        if(p.x<o.x-margin||p.x>o.x+o.z+margin||p.y<bottom-margin||p.y>o.y+o.w+margin)continue;
        vec2 center=o.xy+o.zw*.5;
        vec2 original_point=p;
        if(kind<10){
            float a=prop.z;
            p=center+mat2(cos(a),-sin(a),sin(a),cos(a))*(p-center);
        }
        if(kind==10||kind==11){
            vec2 q=p-(o.xy+vec2(o.z*.5,.4));
            float shadow=cover(rounded(q-vec2(.35,-.4),vec2(o.z*.52,.75),.3));
            c*=1.-shadow*.28;
            vec3 wood=vec3(96,94,54);
            if(kind==11){
                float bottom=prop.w;
                float legheight=max(.3,o.y-bottom);
                timber(c,p,vec2(o.x+2.,bottom+legheight*.5),vec2(.46,legheight*.5),wood*.68);
                timber(c,p,vec2(o.x+o.z-2.,bottom+legheight*.5),vec2(.48,legheight*.5),wood*.60);
                timber(c,p,o.xy+vec2(o.z*.5,-1.1),vec2(o.z*.45,.85),wood*.77);
                form(c,p,o.xy+vec2(o.z*.51,-1.05),vec2(.13,.13),vec3(163,149,78));
            }else{
                timber(c,p,o.xy+vec2(1.5,-.8),vec2(.35,.9),wood*.6);
                timber(c,p,o.xy+vec2(o.z-1.5,-.8),vec2(.35,.9),wood*.6);
            }
            timber(c,p,o.xy+vec2(o.z*.5,.35),vec2(o.z*.5,.4),wood);
            timber(c,p,o.xy+vec2(o.z*.5,.78),vec2(o.z*.51,.14),wood*1.24);
        }else if(kind==13||kind==14){
            timber(c,p,center,o.zw*.5,kind==14?vec3(66,79,49):vec3(80,88,55));
        }else if(kind==12){
            float length=max(0.,o.w-5.);
            vec2 bulb=vec2(o.x+8.,o.y+o.w)+vec2(sin(prop.w),-cos(prop.w))*length;
            vec2 q=p-bulb;
            float glow=exp(-dot(q/vec2(7,10),q/vec2(7,10)));
            c=mix(c,vec3(187,171,96),glow*.24);
            timber(c,p,vec2(bulb.x,(o.y+o.w+bulb.y)*.5),vec2(.055,max(.1,(o.y+o.w-bulb.y)*.5)),vec3(39,53,42));
            float bell=rounded(q-vec2(0,1.1),vec2(2.4-q.y*.30,1.1),.4);
            vec3 brass=vec3(127,126,68)*(.65+.4*sqrt(max(0.,1.-pow(abs(q.x/3.),2.)))-q.x*.07+n*.16);
            c=mix(c,brass,cover(bell));
            form(c,p,bulb-vec2(0,.25),vec2(.7,.4),vec3(242,221,143));
        }else{
            vec2 base=o.xy;
            vec2 q=(p-center)/max(o.zw,vec2(.1));
            // Contact shadows stay soft and close to the support surface.
            c*=1.-exp(-pow(abs((p.x-center.x)/(o.z*.6)),2.)-pow(abs((p.y-base.y)/.16),2.))*.23;
            if(kind==1){
                form(c,p,base+vec2(o.z*.5,o.w*.40),o.zw*vec2(.47,.38),vec3(142,75,43));
                timber(c,p,base+vec2(o.z*.52,o.w*.82),vec2(.035,o.w*.12),vec3(54,64,34));
                form(c,p,base+vec2(o.z*.7,o.w*.84),o.zw*vec2(.22,.06),vec3(99,119,48));
            }else if(kind==2){
                form(c,p,base+vec2(o.z*.5,o.w*.32),o.zw*vec2(.50,.30),vec3(164,149,80));
                for(int slash=0;slash<3;slash++){
                    vec2 z=(p-base)/o.zw-vec2(.28+float(slash)*.20,.37);
                    float score=exp(-pow(abs((z.x-z.y*.25)/.018),2.))*exp(-pow(abs(z.y/.16),4.));
                    c=mix(c,vec3(200,188,122),score*.7);
                }
            }else if(kind==3){
                form(c,p,base+o.zw*vec2(.56,.35),o.zw*vec2(.42,.19),vec3(111,136,105));
                form(c,p,base+o.zw*vec2(.12,.34),o.zw*vec2(.15,.23),vec3(79,102,76));
                form(c,p,base+o.zw*vec2(.82,.41),vec2(.05),vec3(25,43,34));
            }else if(kind==4||kind==7){
                vec2 vessel=base+o.zw*vec2(.50,.42);
                form(c,p,vessel,o.zw*vec2(.43,.40),kind==7?vec3(131,141,108):vec3(124,112,65));
                form(c,p,base+o.zw*vec2(.50,.79),o.zw*vec2(.38,.08),vec3(56,69,44));
                form(c,p,base+o.zw*vec2(.50,.81),o.zw*vec2(.33,.035),vec3(162,155,93));
            }else if(kind==5){
                timber(c,p,base+o.zw*.5,o.zw*vec2(.46,.48),vec3(90,101,65));
                timber(c,p,base+o.zw*vec2(.57,.5),o.zw*vec2(.32,.38),vec3(166,163,115));
            }else{
                form(c,p,base+o.zw*vec2(.5,.31),o.zw*vec2(.38,.29),vec3(68,104,68));
                timber(c,p,base+o.zw*vec2(.5,.68),o.zw*vec2(.14,.20),vec3(80,113,71));
                form(c,p,base+o.zw*vec2(.5,.9),o.zw*vec2(.17,.06),vec3(128,131,79));
            }
        }
        p=original_point;
    }
    float shafts=exp(-pow(abs((p.x-36.+(32.-p.y)*.55)/11.),2.))
        +exp(-pow(abs((p.x-88.+(32.-p.y)*.55)/11.),2.));
    shafts*=smooth_range(3.,9.,p.y)*(1.-smooth_range(28.,34.,p.y));
    c=mix(c,c*vec3(1.28,1.23,1.02)+vec3(9,10,3),clamp(shafts*.34,0.,.5)*sunlight);
    c=mix(c,c*vec3(1.06,1.04,.94),sunlight*.3);
    c=mix(c,c*vec3(.70,.80,.82),storm*.5);
    color=vec4(clamp(c,0.,255.)/255.,mask);
}
