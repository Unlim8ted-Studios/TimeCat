#version 330
uniform sampler2D source;
uniform vec2 direction;
uniform float weights[17];
uniform float offsets[17];
uniform int count;
uniform int alpha_only;
in vec2 uv;
out vec4 color;
void main(){
    vec4 sum=texture(source,uv)*weights[0];
    for(int i=1;i<17;i++){
        if(i>=count)break;
        sum+=(texture(source,uv+direction*offsets[i])+texture(source,uv-direction*offsets[i]))*weights[i];
    }
    color=alpha_only==1?vec4(sum.a):sum;
}
