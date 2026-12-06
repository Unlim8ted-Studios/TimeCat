#version 330
#include "noise.glsl"
uniform float time;
in vec3 root;
in float height;
out vec3 vertex_color;
void main(){
    vec3 p=root;
    if(gl_VertexID==1)p+=vec3(.025*sin(time*.85+root.x)-storm*(.22+.12*sin(time*2.2+root.z)),height,0.);
    vec2 pixel=project(p)*resolution/vec2(960,540);
    gl_Position=vec4(pixel.x/resolution.x*2.-1.,1.-pixel.y/resolution.y*2.,0.,1.);
    vertex_color=vec3(90,108,47);
}
