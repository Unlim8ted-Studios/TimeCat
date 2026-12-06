"""Standalone full-resolution preview, export and reproducible benchmarks."""
import argparse
import statistics
import time

from .renderer import create_renderer,Camera
from .reference import save_image


def viewer(width,height,gpu=True,smoke_frames=0):
    if not gpu:
        from .reference import viewer as cpu_viewer
        return cpu_viewer(width,height)
    import pygame
    import moderngl
    pygame.display.init()
    scene=None
    try:
        def build(size):
            pygame.display.set_mode(size,pygame.OPENGL|pygame.DOUBLEBUF|pygame.RESIZABLE,vsync=0)
            context=moderngl.create_context(require=330)
            return create_renderer(*size,context=context)
        scene=build((width,height));cam=Camera();clock=pygame.time.Clock()
        elapsed=0.;paused=False;running=True;frames=0;caption_time=0.
        while running:
            dt=min(.1,clock.tick(120)/1000)
            for event in pygame.event.get():
                if event.type==pygame.QUIT:running=False
                elif event.type==pygame.KEYDOWN:
                    if event.key==pygame.K_ESCAPE:running=False
                    elif event.key==pygame.K_SPACE:paused=not paused
                    elif event.key==pygame.K_r:cam.x=cam.y=0
                    elif event.key==pygame.K_p:save_image('forest_capture.png',scene.render(cam,elapsed))
                elif event.type==pygame.VIDEORESIZE:
                    scene.close();scene.ctx.release();scene=build((max(320,event.w),max(180,event.h)))
            keys=pygame.key.get_pressed()
            cam.x=max(-8,min(8,cam.x+((keys[pygame.K_d]or keys[pygame.K_RIGHT])-(keys[pygame.K_a]or keys[pygame.K_LEFT]))*dt*3))
            cam.y=max(-2,min(2,cam.y+((keys[pygame.K_w]or keys[pygame.K_UP])-(keys[pygame.K_s]or keys[pygame.K_DOWN]))*dt*1.3))
            if not paused:elapsed+=dt
            scene.draw(cam,elapsed,target=scene.ctx.screen);pygame.display.flip();frames+=1
            caption_time+=dt
            if caption_time>.25:
                pygame.display.set_caption(f'TimeCat forest | {scene.width}x{scene.height} | {clock.get_fps():.0f} FPS | {scene.driver} | WASD move / Space wind / R reset / P capture')
                caption_time=0
            if smoke_frames and frames>=smoke_frames:break
    finally:
        if scene is not None:scene.close();scene.ctx.release()
        pygame.display.quit()


def main(arguments=None):
    parser=argparse.ArgumentParser(description='Full-resolution procedural forest visuals, independent of collisions.')
    parser.add_argument('--output',default='forest.png')
    parser.add_argument('--width',type=int,default=960)
    parser.add_argument('--height',type=int)
    parser.add_argument('--camera-x',type=float,default=0)
    parser.add_argument('--camera-y',type=float,default=0)
    parser.add_argument('--time',type=float,default=0)
    parser.add_argument('--view',action='store_true')
    parser.add_argument('--cpu',action='store_true',help='Use the original CPU reference renderer.')
    parser.add_argument('--benchmark',type=int,default=0,metavar='FRAMES')
    parser.add_argument('--smoke-frames',type=int,default=0)
    options=parser.parse_args(arguments)
    width,height=options.width,options.height or round(options.width*9/16)
    if options.view:
        return viewer(width,height,not options.cpu,options.smoke_frames)
    renderer=create_renderer(width,height,gpu=not options.cpu)
    try:
        camera=Camera(options.camera_x,options.camera_y)
        start=time.perf_counter();image=renderer.render(camera,options.time)
        print(f'{renderer.backend}: {renderer.driver}; {width}x{height}; first frame {time.perf_counter()-start:.3f}s')
        if options.benchmark:
            # Warm shader variants before measuring camera movement and wind.
            for i in range(3):renderer.render(Camera(camera.x+i*.01,camera.y),options.time+i/60)
            samples=[]
            for i in range(max(1,options.benchmark)):
                start=time.perf_counter();renderer.render(Camera(camera.x+i*.02,camera.y),options.time+i/60);samples.append(time.perf_counter()-start)
            ordered=sorted(samples);p95=ordered[min(len(ordered)-1,int(len(ordered)*.95))]
            print(f'Moving camera: mean {statistics.mean(samples)*1000:.2f} ms, p95 {p95*1000:.2f} ms ({1/statistics.mean(samples):.1f} FPS), includes RGB readback')
        save_image(options.output,image)
    finally:renderer.close()


if __name__=='__main__':main()
