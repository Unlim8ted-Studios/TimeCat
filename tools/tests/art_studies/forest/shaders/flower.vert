#version 330
#include "noise.glsl"
uniform float time;
in vec3 root;
in float height;
in vec2 offset;
in vec2 radii;
in float rotation;
in vec3 flower_color;
out vec3 vertex_color;
void main(){
    float sway=.025*sin(time*.85+root.x)-storm*(.22+.12*sin(time*2.2+root.z));
    vec2 top=project(root+vec3(sway,height,0.))*resolution/vec2(960,540);
    vec2 center=top+offset,p=vec2(0);
    int corner=gl_VertexID%3;
    if(corner>0){
        float angle=float(gl_VertexID/3+corner-1)*6.28318530718/16.;
        vec2 q=vec2(cos(angle),sin(angle))*radii;
        p=vec2(q.x*cos(rotation)-q.y*sin(rotation),q.x*sin(rotation)+q.y*cos(rotation));
    }
    p+=center;
    gl_Position=vec4(p.x/resolution.x*2.-1.,1.-p.y/resolution.y*2.,0.,1.);
    vertex_color=flower_color;
}
