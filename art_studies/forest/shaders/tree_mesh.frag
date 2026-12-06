#version 330
#include "noise.glsl"
uniform float seed;
uniform float base_y;
uniform float tree_height;
uniform float pigment_scale;
uniform int foreground;
in vec3 world_position;
in vec3 surface_normal;
layout(location=0)out vec4 color;
void main(){
    // These coordinates belong to the tree, never to the camera or screen.
    vec2 pigment=vec2(world_position.x*pigment_scale+seed,(HORIZON-world_position.y*pigment_scale));
    float n=fbm(pigment,.05);
    float height=(world_position.y-base_y)/tree_height;
    vec3 normal=normalize(surface_normal);
    float illumination=dot(normal,normalize(vec3(-.8,.45,-.55)));
    float light=clamp(.45+.3*illumination+.4*(n-.5)-.25*height,0.,1.);
    vec3 c=foreground==1?mix(vec3(3,16,17),vec3(26,52,35),light):mix(vec3(25,43,33),vec3(79,101,49),light);
    c+=(n-.5)*(foreground==1?4.:13.);
    color=vec4(c,1.);
}
