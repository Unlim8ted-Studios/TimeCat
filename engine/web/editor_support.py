"""Browser-specific adapters for the shared pygame_gui editor."""


def install():
    # The WebAssembly FreeType build needs a filesystem path for packaged fonts;
    # the desktop GUI normally passes BytesIO, which fails in that build.
    from pygame_gui.core import utility
    original=utility.FontResource.load
    if getattr(original,'_timecat_browser',False):return
    def load(resource):
        if isinstance(resource.location,utility.PackageResource):
            resource.location=str(utility.resources.files(resource.location.package)/resource.location.resource)
        return original(resource)
    load._timecat_browser=True
    utility.FontResource.load=load
    # WebAssembly cannot service a blocking queue.join() while worker threads
    # wait for the browser event loop. Load the small UI resources sequentially.
    import pygame_gui.ui_manager as manager
    class BrowserResourceLoader:
        def __init__(self):self.resources=[];self._started=False
        def started(self):return self._started
        def add_resource(self,resource):self.resources.append(resource)
        def start(self):self._started=True
        def update(self):
            resources=self.resources;self.resources=[]
            resources.sort(key=lambda resource:isinstance(resource,utility.SurfaceResource))
            for resource in resources:
                error=resource.load()
                if isinstance(error,Exception):raise error
            return True,1.0
    manager.BlockingThreadedResourceLoader=BrowserResourceLoader
