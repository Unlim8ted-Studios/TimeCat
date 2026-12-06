"""Select the full-resolution forest backend without importing GPU dependencies early."""
from .reference import Camera,Forest as ReferenceForest


def create_renderer(width=960,height=540,seed=612,*,gpu=True,style=None,context=None):
    if not isinstance(width,int) or not isinstance(height,int) or width<1 or height<1 or width*height>4096*4096:
        raise ValueError('Forest dimensions must be positive, at most 16 megapixels')
    reason='GPU rendering disabled'
    if gpu:
        try:
            from .gpu import GPUForest
            return GPUForest(width,height,seed,context=context,style=style)
        except (ImportError,RuntimeError) as error:
            if context is not None:raise
            reason=str(error)
    result=ReferenceForest(width,height,seed,style=style)
    result.backend='CPU';result.driver=reason;result.close=lambda:None
    return result
