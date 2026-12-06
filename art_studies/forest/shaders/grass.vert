#version 330
#include "noise.glsl"
uniform float time;
in vec3 root;
in vec2 shape;
in vec3 blade_color;
out vec3 shade;
void main(){
    float breeze=sin(root.x*.8+root.z*.45+time*.85)*.025
        +sin(root.x*.31-root.z*.23+time*1.13)*.014;
    float wind=breeze-storm*(.22+sin(time*2.2+root.x*.22+root.z*.4)*.12);
    vec3 p=root;
    // Continuous ribbons avoid the whole-pixel jumps of one-pixel line strips.
    int row=gl_VertexID/2;
    float h=float(row)*.5;
    float side=(gl_VertexID%2==0?-1.:1.);
    float width=max(.004,root.z/F*.65)*(1.-h*.88);
    p+=vec3(shape.y*h+wind*h*h+side*width,shape.x*h,0.);
    gl_Position=clip_point(project(p));shade=blade_color;
}
