"""Read and render the editor's authored Markdown documentation locally."""
from pathlib import Path
import html
import re
import base64
import hashlib
import io
import xml.etree.ElementTree as ET
from urllib.parse import quote,urlsplit

ROOT=Path(__file__).resolve().parents[1]/'content/docs'


def svg_image(source,native=False,width=620):
    tree=ET.fromstring(source)
    allowed={'svg','g','rect','path','text','tspan','defs','linearGradient','radialGradient','stop','circle','ellipse','line','polyline','polygon','pattern','clipPath','mask','symbol','use','title','desc'}
    def clean(node):
        for child in list(node):
            if child.tag.rsplit('}',1)[-1] not in allowed:node.remove(child)
            else:clean(child)
        for key,value in list(node.attrib.items()):
            name=key.rsplit('}',1)[-1]
            if name.lower().startswith('on')  or name in ('href','src') and not value.startswith('#') or 'url(' in value and not re.fullmatch(r'url\(#[\w-]+\)',value):del node.attrib[key]
    clean(tree);ET.register_namespace('','http://www.w3.org/2000/svg');data=ET.tostring(tree,encoding='utf-8')
    if not native:return '<img class="docs-diagram" alt="'+html.escape(tree.attrib.get('aria-label','Documentation diagram'),quote=True)+'" src="data:image/svg+xml;base64,'+base64.b64encode(data).decode()+'">'
    from engine.content.cache import cache_directory
    import pygame
    width=max(100,min(1200,int(width)))
    path=cache_directory()/'docs'/(hashlib.sha256(b"resvg-v2"+data+str(width).encode()).hexdigest()+'.png')
    if not path.exists():
        from editor.svg_renderer import png_bytes
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(png_bytes(data.decode('utf-8'),width))
    return '<br><img src="'+html.escape(str(path),quote=True)+'"><br>'


def locate(name,root=ROOT):
    path=(Path(root)/name).resolve()
    if not path.exists() and (Path(root)/'editor'/name).is_file():path=(Path(root)/'editor'/name).resolve()
    if not path.is_relative_to(Path(root).resolve()) or path.suffix.lower()!='.md' or not path.is_file():raise ValueError('Unknown documentation page')
    return path


def catalog(root=ROOT):
    result=[]
    for path in sorted(Path(root).rglob('*.md'),key=lambda p:(p.name!='README.md',str(p))):
        text=path.read_text(encoding='utf-8')
        match=re.search(r'^#\s+(.+)',text,re.M)
        result.append({'path':path.relative_to(root).as_posix(),'title':match[1] if match else path.stem})
    return result


def inline(text,page='README.md',native=False,image_width=620):
    tokens=[]
    def token(value):tokens.append(value);return '\x00'+str(len(tokens)-1)+'\x00'
    text=html.escape(text,quote=True)
    text=re.sub(r'`([^`]+)`',lambda m:token('<code>'+m[1]+'</code>' if not native else '<font face="workshop_code" pixel_size="13" color="#e3c68f">'+m[1]+'</font>'),text)
    def image(match):
        label,url=match.groups();path=(ROOT/Path(page).parent/html.unescape(url)).resolve()
        if not path.is_relative_to(ROOT.resolve()) or path.suffix.lower() not in ('.svg','.png','.jpg','.jpeg','.webp','.gif'):return label
        if not path.exists() and path.name=='workspace.svg':
            guide=ROOT/'editor/01-getting-started.md'
            diagram=re.search(r'<svg\b.*?</svg>',guide.read_text(encoding='utf-8'),re.S) if guide.exists() else None
            if diagram:return token(svg_image(diagram[0],native,image_width))
        if native:
            if path.exists() and path.suffix.lower()=='.svg':return token(svg_image(path.read_text(encoding='utf-8'),True,image_width))
            return token('<i>Illustration: '+label+'</i>')
        return token('<img alt="'+label+'" loading="lazy" src="/docs-assets/'+quote(path.relative_to(ROOT).as_posix())+'">')
    text=re.sub(r'!\[([^\]]*)\]\(([^)]+)\)',image,text)
    def link(match):
        label,url=match.groups();raw=html.unescape(url);parts=urlsplit(raw)
        if parts.scheme and parts.scheme not in ('http','https'):return label
        if not parts.scheme and not raw.startswith('#'):
            path=(ROOT/Path(page).parent/parts.path).resolve()
            if not path.is_relative_to(ROOT.resolve()) or path.suffix!='.md':return label
            raw=path.relative_to(ROOT).as_posix()+('#'+parts.fragment if parts.fragment else '')
        return token('<a href="'+html.escape(raw,quote=True)+'">'+label+'</a>')
    text=re.sub(r'\[([^\]]+)\]\(([^)]+)\)',link,text)
    text=re.sub(r'\*\*(.+?)\*\*',r'<b>\1</b>',text)
    text=re.sub(r'(?<!\*)\*([^*]+)\*(?!\*)',r'<i>\1</i>',text)
    return re.sub(r'\x00(\d+)\x00',lambda m:tokens[int(m[1])],text)


def render(text,page='README.md',native=False,image_width=620):
    diagrams={}
    def diagram(match):
        key='TIMECAT_DIAGRAM_'+str(len(diagrams))
        diagrams[key]=match[0]
        return '\n\n'+key+'\n\n'
    text=''.join(part if index%2 else re.sub(r'<svg\b.*?</svg>',diagram,part,flags=re.S) for index,part in enumerate(re.split(r'(```.*?```)',text,flags=re.S)))
    result=[];paragraph=[];code=None;listing=None;table=False
    def flush():
        if paragraph:result.append(('' if native else '<p>')+inline(' '.join(paragraph),page,native,image_width)+('<br><br>' if native else '</p>'));paragraph.clear()
    def close_list():
        nonlocal listing
        if listing and not native:result.append('</'+listing+'>')
        listing=None
    for line in text.splitlines():
        if code is None and line.strip() in diagrams:
            flush();close_list()
            try:result.append(svg_image(diagrams[line.strip()],native,image_width))
            except (ValueError,ET.ParseError,ImportError,RuntimeError):result.append('<br><i>Documentation diagram</i><br>')
            continue
        if line.startswith('```'):
            flush();close_list()
            if code is None:code=[]
            else:
                escaped=html.escape('\n'.join(code));result.append(('<br><font face="workshop_code" pixel_size="13">'+escaped.replace(' ','&nbsp;').replace('\n','<br>')+'</font><br>') if native else '<pre><code>'+escaped+'</code></pre>');code=None
            continue
        if code is not None:code.append(line);continue
        if not line.strip():flush();close_list();table=False;continue
        heading=re.match(r'^(#{1,6})\s+(.+)',line)
        if heading:
            flush();close_list();level=len(heading[1]);label=inline(heading[2],page,native,image_width)
            slug=re.sub(r'[^\w\s-]','',heading[2].lower());slug=re.sub(r'\s+','-',slug)
            result.append('<font pixel_size="'+str({1:24,2:20,3:17}.get(level,15))+'"><b>'+label+'</b></font><br><br>' if native else '<h'+str(level)+' id="'+html.escape(slug,quote=True)+'">'+label+'</h'+str(level)+'>');continue
        if line.strip().startswith('|'):
            flush();close_list()
            cells=[cell.strip() for cell in line.strip().strip('|').split('|')]
            if all(re.fullmatch(r':?-+:?',cell.replace(' ','')) for cell in cells):continue
            result.append(('<br>' if native else '<div class="docs-table-row">')+' | '.join(inline(cell,page,native,image_width) for cell in cells)+('<br>' if native else '</div>'));continue
        item=re.match(r'^\s*(?:([-*])|\d+\.)\s+(.+)',line)
        if item:
            flush();kind='ul' if item[1] else 'ol'
            if listing!=kind:
                close_list()
                if not native:result.append('<'+kind+'>')
                listing=kind
            result.append('<br>• '+inline(item[2],page,native,image_width)+'<br>' if native else '<li>'+inline(item[2],page,native)+'</li>');continue
        paragraph.append(line.strip())
    flush();close_list()
    if code is not None:result.append('<pre>'+html.escape('\n'.join(code))+'</pre>')
    return ''.join(result) if native else '\n'.join(result)


def page(name='README.md',native=False):
    path=locate(name);name=path.relative_to(ROOT).as_posix()
    text=path.read_text(encoding='utf-8')
    return {'path':name,'text':text,'html':render(text,name,native)}


def search(query):
    terms=query.casefold().split()
    if not terms:return catalog()
    result=[]
    for entry in catalog():
        text=locate(entry['path']).read_text(encoding='utf-8');folded=text.casefold()
        if all(term in folded for term in terms):
            position=folded.find(terms[0]);result.append({**entry,'excerpt':text[max(0,position-60):position+180].replace('\n',' ')})
    return result
