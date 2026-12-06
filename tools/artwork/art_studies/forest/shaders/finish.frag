#version 330
#include "noise.glsl"
uniform sampler2D source;
uniform int stage;
uniform float time;
uniform float flash;
in vec2 uv;
out vec4 color;
void main(){
    vec2 p=screen_point();vec3 c=texture(source,uv).rgb;
    if(stage==0){
        vec2 n=(p-vec2(480,235))/vec2(540,350);
        float vig=clamp((dot(n,n)-.52)*.22,0.,.28)+smooth_range(445.,555.,p.y)*.13;
        c=mix(c,c*vec3(1.13,1.06,.92)+vec3(5,3,0),sunlight*.42);
        c=mix(c,c*vec3(.43,.57,.64)+vec3(3,5,7),storm*.82);
        float heartbeat=pow(.5+.5*sin(time*5.4),8.);
        vig+=storm*smooth_range(.25,1.25,dot(n,n))*(.18+.12*heartbeat);
        color=vec4(c*(1.-vig),1.);
    }else{
        // Travel and streak axes agree: wind blows strongly LEFT, rain falls DOWN.
        float gust=.85+.15*sin(time*1.7);
        vec2 direction=normalize(vec2(-1.9,1.));
        vec2 across=vec2(direction.y,-direction.x);
        vec2 rain=vec2(dot(p,across),dot(p,direction)-time*1150.);
        float streak=0.;
        for(int layer=0;layer<3;layer++){
            float spacing=11.+float(layer)*5.;
            float column=floor((rain.x+float(layer)*51.)/spacing);
            float seed=fract(sin(column*127.1+float(layer)*77.)*43758.5453);
            float lateral=mod(rain.x+float(layer)*51.,spacing)-seed*spacing;
            float line=1.-smooth_range(.3,.9+float(layer)*.3,abs(lateral));
            float along=mod(rain.y*(.8+float(layer)*.23)+seed*197.,143.);
            line*=1.-smooth_range(28.+float(layer)*9.,52.+float(layer)*12.,along);
            streak+=line*(.18+float(layer)*.08);
        }
        c=mix(c,vec3(160,181,190),clamp(streak*storm*gust,0.,.75));
        // Wind-blown leaves and bark at two depths, independent of rain streaks.
        for(int layer=0;layer<2;layer++){
            float depth=float(layer)+1.;
            vec2 field=vec2(p.x+time*(370.+depth*130.),p.y-time*43.);
            vec2 cell=floor(field/vec2(91.,73.));
            float h=fract(sin(dot(cell,vec2(127.1,311.7))+depth*17.)*43758.5453);
            vec2 q=mod(field,vec2(91.,73.))-vec2(20.+h*48.,36.+sin(time*4.+h*15.)*15.);
            q.x+=q.y*.8;
            float leaf=(1.-smooth_range(.6,1.6,length(q/vec2(3.+h*4.,1.2+depth*.4))))*step(.4,h);
            c=mix(c,vec3(36,43,27),leaf*storm*.8);
        }
        // A leader stroke and two sharp illumination pulses, then an afterglow.
        float pulse=smooth_range(0.,.08,flash)*(.25+.75*step(.22,flash));
        pulse=max(pulse,.8*smooth_range(.10,.13,flash)*(1.-smooth_range(.16,.19,flash)));
        float segment=p.y/26.;
        float zigzag=mix(sin(floor(segment)*7.1),sin((floor(segment)+1.)*7.1),fract(segment));
        float bolt_x=640.+zigzag*17.+p.y*.10;
        float bolt=(1.-smooth_range(1.,5.,abs(p.x-bolt_x)))*(1.-smooth_range(220.,360.,p.y));
        c=mix(c,c*1.8+vec3(75,90,110),pulse*.62);
        c+=vec3(170,190,210)*bolt*pulse;
        color=vec4(clamp(c+(noise_at(p,.65,6)-.5)*2.6,0.,255.)/255.,1.);
    }
}
