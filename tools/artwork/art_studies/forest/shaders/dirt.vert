#version 330
uniform float collapse;
uniform vec2 burst_origin;
in vec2 velocity;
in float radius;
in vec3 dirt_color;
out vec3 vertex_color;
void main(){
    float t=max(0.,collapse);
    vec2 p=burst_origin+vec2(velocity.x*t*exp(-t*.45),-velocity.y*t+440.*t*t);
    p.x=mix(p.x,burst_origin.x,min(1.,max(0.,t-.5)*.33));
    int corner=gl_VertexID%3;int tri=gl_VertexID/3;
    float a=float(tri+corner-1)*6.28318530718/5.;
    vec2 d=corner==0?vec2(0):vec2(cos(a+t*velocity.x*.012),sin(a+t*velocity.x*.012))*radius;
    p+=d;gl_Position=vec4(p.x/480.-1.,1.-p.y/270.,0,1);vertex_color=dirt_color;
}
