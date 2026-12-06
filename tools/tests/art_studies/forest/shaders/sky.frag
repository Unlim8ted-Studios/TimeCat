#version 330
#include "noise.glsl"
out vec4 color;
void main(){
    vec2 p=screen_point()+camera*vec2(F/180.,-F/180.);
    vec3 c=mix(vec3(31,56,53),vec3(184,197,178),smooth_range(0.,370.,p.y));
    c+=(fbm(p,.012)-.5)*21.;
    float edge=84.-.13*p.x+28.*sin(p.x/93.)+25.*noise_at(p,.015,2);
    c=mix(c,vec3(22,40,37),(1.-smooth_range(edge-12.,edge+27.,p.y))*.55);
    color=vec4(c,1.);
}
