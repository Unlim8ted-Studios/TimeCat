uniform sampler2DArray noise_maps;
uniform vec2 resolution;
uniform vec2 camera;
uniform float storm;
uniform float sunlight;
uniform float collapse;
uniform float collapse_center;
const float F=710.;
const float HORIZON=238.;
#ifndef VERTEX_STAGE
vec2 screen_point(){return vec2(gl_FragCoord.x-.5,resolution.y-gl_FragCoord.y-.5)*vec2(960.,540.)/resolution;}
#endif
float smooth_range(float a,float b,float x){float t=clamp((x-a)/(b-a),0.,1.);return t*t*(3.-2.*t);}
float noise_at(vec2 p,float scale,int layer){
    p=mod(p*scale+vec2(37.,53.),128.);
    ivec2 i=ivec2(floor(p));vec2 f=fract(p);f=f*f*(3.-2.*f);
    float a=texelFetch(noise_maps,ivec3(i,layer),0).r;
    float b=texelFetch(noise_maps,ivec3((i+ivec2(1,0))%128,layer),0).r;
    float c=texelFetch(noise_maps,ivec3((i+ivec2(0,1))%128,layer),0).r;
    float d=texelFetch(noise_maps,ivec3((i+ivec2(1,1))%128,layer),0).r;
    return mix(mix(a,b,f.x),mix(c,d,f.x),f.y);
}
float fbm(vec2 p,float scale){
    return .50*noise_at(p,scale,0)+.26*noise_at(p,scale*2.,1)+.14*noise_at(p,scale*4.,2)+.07*noise_at(p,scale*8.,3)+.03*noise_at(p,scale*16.,4);
}
vec3 falling_point(vec3 p){
    float nearby=exp(-pow((p.x-collapse_center)/8.,2.))*(1.-smooth_range(18.,38.,p.z));
    float t=max(0.,collapse-.15);
    p.x+=(collapse_center-p.x)*nearby*min(.30*t,.85);
    p.y-=7.*t*t*nearby;
    return p;
}
vec2 project(vec3 original){vec3 p=falling_point(original);return vec2(480.+F*(p.x-camera.x)/p.z,HORIZON-F*(p.y-camera.y)/p.z);}
vec4 clip_point(vec2 p){return vec4(p.x/480.-1.,1.-p.y/270.,0.,1.);}
vec4 project_mesh(vec3 p){
    vec2 point=project(p);float near=.1,far=500.;float z=falling_point(p).z;
    return vec4((point/vec2(480,270)-vec2(1))*vec2(1,-1)*z,
                z*(far+near)/(far-near)-2.*far*near/(far-near),z);
}
