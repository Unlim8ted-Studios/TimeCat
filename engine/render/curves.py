"""Cached reusable vector curve sampling for authored drawing graphs."""
from functools import lru_cache

@lru_cache(maxsize=4096)
def quadratic(start,control,end,samples=5):
    samples=max(2,min(128,int(samples)))
    return tuple(((1-t)**2*start[0]+2*(1-t)*t*control[0]+t*t*end[0],
                  (1-t)**2*start[1]+2*(1-t)*t*control[1]+t*t*end[1])
                 for t in (i/(samples-1) for i in range(samples)))
