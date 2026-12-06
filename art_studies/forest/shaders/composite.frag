#version 330
uniform sampler2D background;
uniform sampler2D foreground;
uniform sampler2D coverage;
uniform int mode;
uniform float amount;
in vec2 uv;
out vec4 color;
void main(){
    vec4 b=texture(background,uv),f=texture(foreground,uv);
    float a=(mode==0||mode==3)?f.a:mode==1?texture(coverage,uv).r:amount;
    color=vec4(mode==3?b.rgb*(1.-a)+f.rgb:mix(b.rgb,f.rgb,clamp(a,0.,1.)),1.);
}
