#version 330
#include "noise.glsl"
in vec3 position;
out vec2 world_position;
void main(){world_position=position.xz;gl_Position=project_mesh(position);}
