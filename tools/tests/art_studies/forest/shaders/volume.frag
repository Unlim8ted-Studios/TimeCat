#version 330
#include "noise.glsl"
uniform vec4 lobes[16];
uniform int count;
uniform float depth;
uniform float seed;
uniform int cloud;
uniform vec3 base_color;
uniform vec3 highlight;
uniform float roughness;
out vec4 color;
void main(){
    vec2 p=screen_point()+camera*vec2(F/depth,-F/depth);
    if(cloud==1)p+=(vec2(noise_at(p,.014,5),noise_at(p+vec2(91,17),.019,6))-.5)*roughness*35.;
    float d=-10.;float k=cloud==1?.13:.17;
    for(int i=0;i<count;i++){
        float a=1.-length((p-lobes[i].xy)/lobes[i].zw);
        float h=clamp(.5+.5*(a-d)/k,0.,1.);
        d=mix(d,a,h)+k*h*(1.-h);
    }
    float n=fbm(p+vec2(seed,0),cloud==1?.025:.03);
    d+=(cloud==1?.16:.40)*(n-.5);
    if(cloud==1)d+=(noise_at(p+vec2(seed),.08,5)-.5)*roughness*.17;
    if(cloud==1){
        float a=smooth_range(-.115,.06,d);
        float shadow=smooth_range(.02,.73,d)*(.48+.40*noise_at(p,.009,3))+.16*smooth_range(20.,180.,p.y)*noise_at(p,.014,2);
        color=vec4(mix(vec3(225,229,215),vec3(145,158,143),clamp(shadow,0.,1.))+(n-.5)*13.,a);
    }else{
        float shade=clamp(.55+.55*(1.-smooth_range(.04,.63,d))+.55*(n-.5)-.52*smooth_range(240.,405.,p.y),0.,1.);
        color=vec4(mix(base_color,highlight,shade)+(n-.5)*12.,smooth_range(-.10,.035,d));
    }
}
