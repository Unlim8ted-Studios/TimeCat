#version 330
uniform vec2 resolution;
in vec2 position;
in vec3 shade;
out vec3 vertex_color;
void main(){gl_Position=vec4(position.x/resolution.x*2.-1.,1.-position.y/resolution.y*2.,0.,1.);vertex_color=shade;}
