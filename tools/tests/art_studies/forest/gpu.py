"""Full-resolution GPU implementation of the procedural forest study.

Noise, shading, terrain, trees, wind and compositing run on the GPU.
Geometry buffers live across frames;
only uniforms change during playback.
"""
from pathlib import Path
from functools import lru_cache
import math
import numpy as np
import cv2

from .reference import Forest,Camera,F,HORIZON,mix,smooth

SHADERS=Path(__file__).with_name('shaders')

@lru_cache(maxsize=32)
def blur_kernel(sigma):
    radius=min(32,math.ceil(sigma*4))
    raw=np.exp(-np.arange(radius+1,dtype='f8')**2/(2*sigma*sigma))
    raw/=raw[0]+2*raw[1:].sum()
    weights=np.zeros(17,dtype='f4');offsets=np.zeros(17,dtype='f4');weights[0]=raw[0]
    count=1
    for i in range(1,radius+1,2):
        a,b=raw[i],raw[i+1]if i<radius else 0
        weights[count]=a+b;offsets[count]=(i*a+(i+1)*b)/(a+b);count+=1
    return weights.tobytes(),offsets.tobytes(),count


class GPUForest:
    backend='GPU'

    def __init__(self,width=960,height=540,seed=612,*,context=None,style=None):
        import moderngl
        self.gl=moderngl;self.owns_context=context is None
        self.ctx=context or moderngl.create_standalone_context(require=330)
        self.driver=self.ctx.info.get('GL_RENDERER','OpenGL')
        self.width,self.height=int(width),int(height)
        self.scene=Forest(self.width,self.height,seed,style=style)
        self.style=self.scene.style;self.resources=[];self.programs={};self.quads={}
        self.noise=self.keep(self.ctx.texture_array((128,128,7),1,np.stack(self.scene.noise.maps).tobytes(),dtype='f4'))
        self.noise.filter=(moderngl.NEAREST,moderngl.NEAREST)
        self.targets={name:self.target() for name in ('scene0','scene1','base','layer','blur_x','blur_y','terrain','cover','cover_x','cover_y','finish')}
        self.output=self.keep(self.ctx.texture((self.width,self.height),4,dtype='f1'))
        self.output.filter=(moderngl.NEAREST,moderngl.NEAREST)
        self.output_fbo=self.keep(self.ctx.framebuffer([self.output]))
        self.mrt=self.keep(self.ctx.framebuffer([self.targets['terrain'][0],self.targets['cover'][0]]))
        for name in ('sky','volume','blur','dilate','composite','finish','house'):
            self.program(name,'fullscreen.vert',name+'.frag')
            self.quads[name]=self.keep(self.ctx.vertex_array(self.programs[name],[]))
        self.program('terrain','terrain.vert','terrain.frag')
        self.program('grass','grass.vert','grass.frag')
        self.program('geometry','geometry.vert','geometry.frag')
        self.program('flower','flower.vert','geometry.frag')
        self.program('flower_stem','flower_stem.vert','geometry.frag')
        self.program('tree_mesh','tree_mesh.vert','tree_mesh.frag')
        self.program('dirt','dirt.vert','geometry.frag')
        rng=np.random.default_rng(846)
        particles=np.column_stack((rng.normal(0,235,2800),rng.uniform(80,530,2800),rng.uniform(1,7,2800),rng.uniform(42,115,2800),rng.uniform(28,76,2800),rng.uniform(18,46,2800))).astype('f4')
        dirt=self.keep(self.ctx.buffer(particles.tobytes()))
        self.dirt_vao=self.keep(self.ctx.vertex_array(self.programs['dirt'],[(dirt,'2f 1f 3f /i','velocity','radius','dirt_color')]))
        self.tree_depth=self.keep(self.ctx.depth_renderbuffer((self.width,self.height)))
        self.tree_fbo=self.keep(self.ctx.framebuffer([self.source('layer')],self.tree_depth))
        self.geometry_buffer=self.keep(self.ctx.buffer(reserve=1024*1024,dynamic=True))
        self.geometry_vao=self.keep(self.ctx.vertex_array(self.programs['geometry'],[(self.geometry_buffer,'2f 3f','position','shade')]))
        self.hills=[self.build_hill(hill,index) for index,hill in enumerate(self.scene.hills)]
        self.flower_batches=[self.build_flowers(index)for index in range(len(self.scene.hills))]
        self.tree_meshes={};self.tree_data={};self.camera_key=None
        for rings,base,h,rad,seed in self.scene.tree_meshes:
            tangent=np.roll(rings,-1,axis=1)-np.roll(rings,1,axis=1)
            vertical=np.gradient(rings,axis=0)
            normals=np.cross(vertical,tangent);normals/=np.maximum(1e-8,np.linalg.norm(normals,axis=-1,keepdims=True))
            data=np.concatenate((rings,normals),axis=-1).astype('f4')
            indices=[]
            for row in range(len(rings)-1):
                for col in range(16):
                    a=row*16+col;b=row*16+(col+1)%16
                    indices.extend((a,a+16,b,b,a+16,b+16))
            vb=self.keep(self.ctx.buffer(data.tobytes()));ib=self.keep(self.ctx.buffer(np.asarray(indices,dtype='i4').tobytes()))
            self.tree_meshes[seed]=self.keep(self.ctx.vertex_array(self.programs['tree_mesh'],[(vb,'3f 3f','position','normal')],ib))
        self.current='scene0';self.last_timing={};self.atmosphere={};self.house_target=None;self.house_pose=None;self.house_image=None

    def keep(self,resource):self.resources.append(resource);return resource

    def target(self):
        texture=self.keep(self.ctx.texture((self.width,self.height),4,dtype='f2'))
        texture.repeat_x=texture.repeat_y=False
        texture.filter=(self.gl.NEAREST,self.gl.NEAREST)
        return texture,self.keep(self.ctx.framebuffer([texture]))

    def source(self,name):return self.targets[name][0]
    def fbo(self,name):return self.targets[name][1]

    def program(self,name,vertex,fragment,geometry=None):
        def source(filename):
            text=(SHADERS/filename).read_text().replace('#include "noise.glsl"',(SHADERS/'noise.glsl').read_text())
            return text.replace('#version 330','#version 330\n#define VERTEX_STAGE') if filename.endswith(('.vert','.geom')) else text
        extra={'geometry_shader':source(geometry)}if geometry else{}
        self.programs[name]=self.keep(self.ctx.program(vertex_shader=source(vertex),fragment_shader=source(fragment),**extra))

    @staticmethod
    def uniforms(program,**values):
        for name,value in values.items():
            if name in program:program[name].value=value

    def common(self,program,cam):
        self.noise.use(0)
        self.uniforms(program,noise_maps=0,resolution=(self.width,self.height),camera=(float(cam.x),float(cam.y)))
        self.uniforms(program,**{key:float(self.atmosphere.get(key,0))for key in ('sunlight','storm','collapse','collapse_center','flash')})

    def quad(self,name,target,cam=None,**values):
        program=self.programs[name]
        if cam is not None:self.common(program,cam)
        self.uniforms(program,**values)
        framebuffer=target if hasattr(target,'use') else self.fbo(target)
        framebuffer.use();self.ctx.viewport=(0,0,*framebuffer.size)
        self.quads[name].render(vertices=3)

    def copy(self,source,target):self.ctx.copy_framebuffer(self.fbo(target),self.fbo(source))

    def blur(self,source,sigma,alpha=False,first='blur_x',second='blur_y'):
        sigma=max(.12,float(sigma)*self.height/540)
        weights,offsets,count=blur_kernel(sigma)
        self.programs['blur']['weights'].write(weights);self.programs['blur']['offsets'].write(offsets)
        texture=self.source(source);texture.filter=(self.gl.LINEAR,self.gl.LINEAR);texture.use(1)
        self.quad('blur',first,source=1,direction=(1/self.width,0),count=count,alpha_only=int(alpha))
        texture.filter=(self.gl.NEAREST,self.gl.NEAREST)
        texture=self.source(first);texture.filter=(self.gl.LINEAR,self.gl.LINEAR);texture.use(1)
        self.quad('blur',second,source=1,direction=(0,1/self.height),count=count,alpha_only=0)
        texture.filter=(self.gl.NEAREST,self.gl.NEAREST)
        return second

    def composite(self,foreground,coverage=None,amount=None,premultiplied=False):
        target='scene1'if self.current=='scene0'else'scene0'
        self.source(self.current).use(1);self.source(foreground).use(2)
        if coverage:self.source(coverage).use(3)
        self.quad('composite',target,background=1,foreground=2,coverage=3,mode=3 if premultiplied else 1 if coverage else 2 if amount is not None else 0,amount=amount or 0)
        self.current=target

    def build_hill(self,hill,index):
        # Match the reference's depth sampling, with sub-pixel cross sections.
        u=np.linspace(-1.5,2.5,1800,dtype=np.float32)
        z=np.linspace(hill.zfar,hill.znear,170,dtype=np.float32)
        xx=(u[None,:]*960-480)*z[:,None]/F
        zz=np.broadcast_to(z[:,None],xx.shape)
        yy=hill.profile(xx,zz)
        vertices=np.stack((xx,yy,zz),axis=-1).astype('f4')
        rows,cols=xx.shape
        i=np.arange((rows-1)*(cols-1),dtype=np.int32)
        a=(i//(cols-1))*cols+i%(cols-1)
        indices=np.stack((a,a+cols,a+1,a+1,a+cols,a+cols+1),axis=1).astype('i4')
        vb=self.keep(self.ctx.buffer(vertices.tobytes()));ib=self.keep(self.ctx.buffer(indices.tobytes()))
        terrain=self.keep(self.ctx.vertex_array(self.programs['terrain'],[(vb,'3f','position')],ib))
        x,y,z,length,lean,shade=self.scene.grass[index]
        n=self.scene.noise.fbm(x,z,1.15);b=self.scene.noise.sample(x,z,.45,4)
        light=np.clip(.43*n+.57*b+.08*np.sin(x*.7+z*1.6)+(shade-.5)*.17,0,1)
        palette=np.array([mix(mix(hill.colors[0],hill.colors[1],smooth(.15,.52,v)),hill.colors[2],smooth(.37,.70,v)*.85)for v in np.linspace(0,1,16)])
        bins=np.clip((light*15).astype(int),0,15)
        depth=np.clip(((hill.zfar-z)/(hill.zfar-hill.znear)*5).astype(int),0,4)
        order=np.argsort(depth*16+bins,kind='stable')
        blades=np.column_stack((x,y,z,length,lean,palette[bins])).astype('f4')[order]
        gb=self.keep(self.ctx.buffer(blades.tobytes()))
        grass=self.keep(self.ctx.vertex_array(self.programs['grass'],[(gb,'3f 2f 3f /i','root','shape','blade_color')]))
        return terrain,grass,len(blades)

    def volume(self,cam,description,cloud):
        p=self.programs['volume'];self.common(p,cam)
        lobes=np.zeros((16,4),dtype='f4');lobes[:len(description['lobes'])]=description['lobes']
        p['lobes'].write(lobes.tobytes())
        self.quad('volume','layer',count=len(description['lobes']),depth=float(description['depth']),seed=float(description['seed']),cloud=int(cloud),roughness=float(self.style.get('cloud_roughness',.6)),base_color=tuple(description.get('base',[0,0,0])),highlight=tuple(description.get('highlight',[0,0,0])))
        coverage=self.blur('layer',2.5 if cloud else 1.35,alpha=True)
        self.composite('layer',coverage)

    def tree(self,cam,tree,foreground=False):
        rings,base,h,rad,seed=tree
        if seed not in self.tree_data:
            hulls=[]
            if not foreground:
                p=self.scene.pixel(cam.project(rings))
                hulls=[cv2.convexHull(np.concatenate((first,second)))for first,second in zip(p,p[1:])]
            center=cam.project(base);top=cam.project(base+[0,h,0])
            self.tree_data[seed]=(hulls,center,max(1,float(center[1]-top[1])),rad*F/base[2])
        hulls,center,height,width=self.tree_data[seed]
        self.tree_fbo.use();self.tree_fbo.clear()
        self.ctx.enable(self.gl.DEPTH_TEST)
        program=self.programs['tree_mesh'];self.common(program,cam)
        self.uniforms(program,seed=float(seed),base_y=float(base[1]),tree_height=float(h),pigment_scale=float(F/base[2]),foreground=int(foreground))
        self.tree_meshes[seed].render();self.ctx.disable(self.gl.DEPTH_TEST)
        blurred=self.blur('layer',2.7 if foreground else .8)
        self.composite(blurred,premultiplied=True)
        if foreground or self.atmosphere.get('collapse',0)>0:return
        rng=np.random.default_rng(seed+3)
        for t in np.linspace(.23,.74,4 if h>6 else 2):
            t+=rng.uniform(-.025,.025)
            q=cam.project(base+[rng.uniform(-.2,.2)*rad,h*t,-rad*.30]);point=self.scene.pixel(q);radius=max(1,int(height*.015*self.scene.sy))
            inside=any(cv2.pointPolygonTest(hull,(float(point[0]),float(point[1])),False)>=0 for hull in hulls)
            if 0<=point[0]<self.width and 0<=point[1]<self.height and inside:
                self.copy(self.current,'layer');self.geometry(self.circle_vertices(point,radius,radius,0,(151,128,46)),'layer')
                blurred=self.blur('layer',.55);self.composite(blurred,amount=.75)

    def geometry(self,vertices,target,mode=None):
        if not len(vertices):return
        data=np.asarray(vertices,dtype='f4').reshape(-1,5).tobytes()
        if len(data)>self.geometry_buffer.size:self.geometry_buffer.orphan(len(data))
        self.geometry_buffer.write(data)
        self.uniforms(self.programs['geometry'],resolution=(self.width,self.height))
        self.fbo(target).use();self.geometry_vao.render(mode=mode or self.gl.TRIANGLES,vertices=len(data)//20)

    @staticmethod
    def circle_vertices(center,rx,ry,angle,color,segments=16):
        center=(float(center[0]),float(center[1]))
        result=[];c,s=math.cos(angle),math.sin(angle)
        def point(a):
            x,y=math.cos(a)*rx,math.sin(a)*ry
            return (center[0]+x*c-y*s,center[1]+x*s+y*c,*color)
        for i in range(segments):result.extend([(*center,*color),point(i*math.tau/segments),point((i+1)*math.tau/segments)])
        return result

    def birds(self,cam):
        lines=[]
        for x,y in self.style['birds']:
            p=self.scene.pixel(cam.project(Camera.unproject(x,y,150)))
            a=p+[-5*self.scene.sx,2*self.scene.sy];b=p+[5*self.scene.sx,-2*self.scene.sy]
            lines.extend([(*a,48,79,70),(*p,48,79,70),(*p,48,79,70),(*b,48,79,70)])
        self.copy(self.current,'layer');self.ctx.line_width=max(1,int(self.scene.sy*2));self.geometry(lines,'layer',self.gl.LINES)
        blurred=self.blur('layer',1);self.composite(blurred,amount=.35)

    def build_flowers(self,index):
        stems=[];petals=[]
        for hi,x,y,z,h,r,phase in sorted(self.scene.flowers,key=lambda f:-f[3]):
            if hi!=index:continue
            stems.append((x,y,z,h))
            size=r*F/z*self.scene.sx;color=(153,83,36)if index==0 else(113,66,37)
            for k in range(5):
                angle=phase+math.tau*k/5
                offset=(math.cos(angle)*size*.6,math.sin(angle)*size*.30)
                petals.append((x,y,z,h,*offset,max(1,int(size*.52)),max(1,int(size*.33)),angle*.35,*color))
            radius=max(1,int(size*.27));color=(220,166,78)if index==0 else(158,105,57)
            petals.append((x,y,z,h,0,0,radius,radius,0,*color))
        if not stems:return None
        vb=self.keep(self.ctx.buffer(np.asarray(petals,dtype='f4').tobytes()))
        sb=self.keep(self.ctx.buffer(np.asarray(stems,dtype='f4').tobytes()))
        flowers=self.keep(self.ctx.vertex_array(self.programs['flower'],[(vb,'3f 1f 2f 2f 1f 3f /i','root','height','offset','radii','rotation','flower_color')]))
        stems_vao=self.keep(self.ctx.vertex_array(self.programs['flower_stem'],[(sb,'3f 1f /i','root','height')]))
        return flowers,stems_vao,len(petals),len(stems)

    def flowers(self,cam,index,t):
        batch=self.flower_batches[index]
        if batch is None:return
        flowers,stems,count,stem_count=batch
        for name in ('flower','flower_stem'):
            self.common(self.programs[name],cam);self.uniforms(self.programs[name],time=float(t))
        self.ctx.line_width=max(1,int(self.scene.sy))
        stems.render(self.gl.LINES,vertices=2,instances=stem_count)
        flowers.render(vertices=48,instances=count)

    def hill_coverage(self,blur):
        self.source('cover').use(1)
        self.quad('dilate','cover_x',source=1,direction=(1/self.width,0),radius=1)
        self.source('cover_x').use(1)
        self.quad('dilate','cover_y',source=1,direction=(0,1/self.height),radius=max(1,round(10*self.scene.sy)))
        return self.blur('cover_y',blur,first='cover_x',second='cover')

    def draw(self,cam=None,t=0,target=None,atmosphere=None):
        cam=cam or Camera()
        weather=self.style.get('atmosphere',{})
        a=weather.get('storm_start_camera_x',-2.8);b=weather.get('storm_full_camera_x',-.9)
        progress=max(0,min(1,(cam.x-a)/max(.01,b-a)))
        self.atmosphere={'sunlight':1-progress,'storm':progress,**(atmosphere or {})}
        key=(float(cam.x),float(cam.y),self.atmosphere.get('collapse',0));self.ctx.disable(self.gl.BLEND|self.gl.DEPTH_TEST)
        self.ctx.viewport=(0,0,self.width,self.height)
        if key!=self.camera_key:
            self.tree_data.clear();self.current='scene0';self.quad('sky',self.current,cam)
            for cloud in self.style['clouds']:self.volume(cam,cloud,True)
            self.birds(cam)
            for crown in self.style['crowns']:self.volume(cam,crown,False)
            for tree in self.scene.tree_meshes[:4]:self.tree(cam,tree)
            self.copy(self.current,'base');self.camera_key=key
        self.current='scene0';self.copy('base',self.current)
        for index,hill in enumerate(self.scene.hills):
            self.copy(self.current,'terrain');self.fbo('cover').clear()
            terrain,grass,count=self.hills[index];self.mrt.use()
            program=self.programs['terrain'];self.common(program,cam)
            self.uniforms(program,dark_color=tuple(hill.colors[0]),middle_color=tuple(hill.colors[1]),light_color=tuple(hill.colors[2]))
            terrain.render()
            self.fbo('terrain').use();self.common(self.programs['grass'],cam);self.uniforms(self.programs['grass'],time=float(t))
            self.ctx.line_width=max(1,round(self.scene.sy*(1 if index==0 else 1.2)))
            grass.render(self.gl.TRIANGLE_STRIP,vertices=6,instances=count);self.flowers(cam,index,t)
            # Soften the rendered hill layer without ever lowering its resolution.
            blurred=self.blur('terrain',hill.blur)
            coverage=self.hill_coverage(hill.blur)
            self.composite(blurred,coverage)
        for tree in self.scene.tree_meshes[4:]:self.tree(cam,tree,True)
        collapse=self.atmosphere.get('collapse',0)
        if 0<collapse<3:
            self.fbo(self.current).use();self.ctx.viewport=(0,0,self.width,self.height)
            self.uniforms(self.programs['dirt'],collapse=float(collapse),burst_origin=tuple(self.atmosphere.get('burst_origin',(480,440))))
            self.dirt_vao.render(vertices=15,instances=2800)
        self.source(self.current).use(1);self.quad('finish','finish',cam,source=1,stage=0,time=float(t))
        blurred=self.blur('finish',.52);self.source(blurred).use(1)
        self.quad('finish',target or self.output_fbo,cam,source=1,stage=1,time=float(t))
        return self.output

    def render(self,cam=None,t=0,atmosphere=None):
        if self.owns_context:
            with self.ctx:
                self.draw(cam,t,atmosphere=atmosphere)
                raw=self.output_fbo.read(components=3,alignment=1)
        else:
            self.draw(cam,t,atmosphere=atmosphere)
            raw=self.output_fbo.read(components=3,alignment=1)
        return np.frombuffer(raw,dtype=np.uint8).reshape(self.height,self.width,3)[::-1].copy()

    def render_house(self,width,height,seed=53,wall_color=(139,111,63),roof_color=(43,66,55),uv_bounds=(0,0,1,1),objects=()):
        width,height=max(1,int(width)),max(1,int(height))
        pose=(width,height,seed,tuple(wall_color),tuple(roof_color),tuple(uv_bounds),tuple(objects),self.atmosphere.get('sunlight',1),self.atmosphere.get('storm',0))
        if pose==self.house_pose:return self.house_image
        with self.ctx:
            if self.house_target is None or self.house_target[0]!=(width,height):
                if self.house_target is not None:
                    for resource in self.house_target[1:]:resource.release();self.resources.remove(resource)
                texture=self.keep(self.ctx.texture((width,height),4,dtype='f1'))
                self.house_target=((width,height),self.keep(self.ctx.framebuffer([texture])),texture)
            framebuffer=self.house_target[1]
            self.common(self.programs['house'],Camera())
            geometry=np.zeros((64,4),dtype='f4');properties=np.zeros((64,4),dtype='f4')
            for i,record in enumerate(objects[:64]):geometry[i]=record[:4];properties[i]=record[4:]
            self.programs['house']['objects'].write(geometry.tobytes())
            self.programs['house']['properties'].write(properties.tobytes())
            self.quad('house',framebuffer,seed=float(seed),wall_color=tuple(wall_color),roof_color=tuple(roof_color),uv_bounds=tuple(uv_bounds),object_count=min(len(objects),64))
            raw=framebuffer.read(components=4,alignment=1)
        self.house_image=np.frombuffer(raw,dtype=np.uint8).reshape(height,width,4)[::-1].copy();self.house_pose=pose
        return self.house_image

    def close(self):
        if not self.resources:return
        if self.owns_context:
            with self.ctx:
                for resource in reversed(self.resources):resource.release()
            self.ctx.release()
        else:
            for resource in reversed(self.resources):resource.release()
        self.resources.clear()

    def __enter__(self):return self
    def __exit__(self,*args):self.close()
