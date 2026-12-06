"""Rebuild PNG and Windows ICO exports from the editable pixel-vector icon."""
from pathlib import Path
import os


def main():
    os.environ.setdefault('SDL_VIDEODRIVER','dummy')
    import pygame
    import io
    import struct
    folder=Path(__file__).resolve().parents[2]/'content/branding/icons'
    surface=pygame.image.load(str(folder/'timecat.svg'))
    surface=pygame.transform.scale(surface,(256,256))
    pygame.image.save(surface,str(folder/'timecat.png'))
    sizes=(16,24,32,48,64,128,256);chunks=[];entries=[];offset=6+16*len(sizes)
    for size in sizes:
        stream=io.BytesIO()
        pygame.image.save(pygame.transform.scale(surface,(size,size)),stream,'icon.png')
        chunk=stream.getvalue();chunks.append(chunk)
        entries.append(struct.pack('<BBBBHHII',size%256,size%256,0,0,1,32,len(chunk),offset))
        offset+=len(chunk)
    (folder/'timecat.ico').write_bytes(struct.pack('<HHH',0,1,len(sizes))+b''.join(entries)+b''.join(chunks))
    print('Built content/branding/icons/timecat.png and timecat.ico')


if __name__=='__main__':main()
