#version 330
#include "noise.glsl"
uniform vec3 dark_color;
uniform vec3 middle_color;
uniform vec3 light_color;
in vec2 world_position;
layout(location=0)out vec4 color;
layout(location=1)out vec4 coverage;
void main(){
    float n=fbm(world_position,1.15),b=noise_at(world_position,.45,4);
    float patches=clamp(.43*n+.57*b+.08*sin(world_position.x*.7+world_position.y*1.6),0.,1.);
    vec3 c=mix(dark_color,middle_color,smooth_range(.18,.54,patches));
    c=mix(c,light_color,smooth_range(.37,.70,patches)*.86);
    c+=(noise_at(world_position,8.,3)-.5)*12.;
    color=vec4(c,1.);coverage=vec4(1.);
}
