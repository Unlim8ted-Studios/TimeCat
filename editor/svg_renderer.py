"""Render SVG artwork with text, viewBox, gradients, masks and clipping intact."""
import io
import re
import xml.etree.ElementTree as ET


def png_bytes(source,width=None):
    import resvg_py
    tree=ET.fromstring(source)
    # SVGs are local artwork; only internal references may resolve resources.
    def clean(node):
        for child in list(node):
            if child.tag.rsplit('}',1)[-1] in ('script','foreignObject','image'):
                node.remove(child)
            else:clean(child)
        for key,value in list(node.attrib.items()):
            name=key.rsplit('}',1)[-1].lower()
            if name.startswith('on') or name in ('href','src') and not value.startswith('#') or any(not part.strip(' \"\'').startswith('#') for part in re.findall(r'url\((.*?)\)',value)):
                del node.attrib[key]
    clean(tree)
    return resvg_py.svg_to_bytes(svg_string=ET.tostring(tree,encoding='unicode'),width=width,
        font_family='Segoe UI',sans_serif_family='Segoe UI')


def surface(pygame,source,width=None):
    return pygame.image.load(io.BytesIO(png_bytes(source,width)),'diagram.png')
