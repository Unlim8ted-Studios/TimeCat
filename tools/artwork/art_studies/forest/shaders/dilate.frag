#version 330
uniform sampler2D source;
uniform vec2 direction;
uniform int radius;
in vec2 uv;
out vec4 color;
void main(){
    float value=texture(source,uv).r;
    if(value==1.){color=vec4(1);return;}
    for(int i=1;i<=64;i++){
        if(i>radius)break;
        value=max(value,max(texture(source,uv+direction*float(i)).r,texture(source,uv-direction*float(i)).r));
        if(value==1.)break;
    }
    color=vec4(value);
}
