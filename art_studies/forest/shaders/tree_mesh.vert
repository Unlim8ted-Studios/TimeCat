#version 330
#include "noise.glsl"
in vec3 position;
in vec3 normal;
out vec3 world_position;
out vec3 surface_normal;
void main(){
    world_position=position;surface_normal=normal;
    gl_Position=project_mesh(position);
}
