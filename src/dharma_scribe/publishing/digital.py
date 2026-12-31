"""EPUB 3 with relative typography, EPUB navigation and NCX fallback."""
from html import escape as e
from datetime import datetime,timezone
from xml.etree import ElementTree as ET
from zipfile import ZipFile,ZIP_DEFLATED,ZIP_STORED
from ..asr.models import digest

XML='<?xml version="1.0" encoding="utf-8"?>'
CSS="""
body{margin:5%;line-height:1.85;font-family:serif;overflow-wrap:anywhere;word-wrap:break-word}
h1,h2,h3{font-weight:normal;line-height:1.5;page-break-after:avoid;break-after:avoid}
h1{border-bottom:1px solid;padding-bottom:.45em;margin:1.1em 0}
h2{margin:1.3em 0 .5em;font-family:sans-serif}
h3{font-size:1em;letter-spacing:.06em;margin:1.1em 0 .3em}
p{margin:.35em 0;orphans:2;widows:2}
.p{text-indent:2em;text-align:justify}
.med{margin:.9em 0}
.quote,.note{margin:1em 3%;padding-left:.8em;border-left:.12em solid}
.note,.credit,.shortcut,.path{font-size:.88em}
.quote,.verse{font-family:KaiTi,STKaiti,serif}
.verse{margin:.3em 0 1.3em;page-break-inside:avoid;break-inside:avoid}
.path{line-height:1.65;margin-top:1.5em;page-break-after:avoid}
a{color:inherit;text-decoration:underline}
.shortcut{margin:0 0 .8em 1.3em}
.notice,.back{border-top:1px solid;margin:2em 0 0;padding-top:.8em;font-size:.88em}
ol{list-style:none;padding-left:.8em}
li{margin:.45em 0}
img{width:100%;height:auto}
"""


def cover(book):
    text=e(book["title"])
    size=min(86,810/max(1,len(book["title"])))
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="1440" viewBox="0 0 1000 1440">
<rect width="1000" height="1440" fill="#f8f5eb"/>
<g fill="none" stroke="#997449" stroke-width="2"><path d="M86 106 H914 M86 1334 H914"/>
<circle cx="500" cy="848" r="134"/><path d="M500 172 v84"/></g>
<g fill="#153e3b" text-anchor="middle" font-family="serif">
<text x="500" y="409" font-size="{size}">{text}</text>
<text x="500" y="525" font-size="47">{e(book["subtitle"])}</text>
<text x="500" y="647" font-size="33">{e(book["author"])}</text></g>
<path fill="#c4cfc2" d="M0 948L157 900 271 926 479 808 711 911 783 888 1000 951V1280H0Z"/>
<path fill="#7e9a91" d="M0 1032L223 963 383 1013 611 886 1000 1041V1280H0Z"/>
<path fill="#264f4b" d="M0 996Q260 1036 463 1149Q679 1081 1000 983V1280H0Z"/>
<text x="500" y="1216" text-anchor="middle" font-size="31" fill="white">{e(book["stamp"])}</text></svg>'''


def page(title,body):
    return XML+f'''<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="zh-CN">
<head><title>{e(title)}</title><link rel="stylesheet" type="text/css" href="style.css"/></head><body>{body}</body></html>'''


def build(target,book,opt):
    name=book["title"]+" · "+book["subtitle"]
    identifier="urn:sha256:"+digest(book)
    css=CSS+f'h1{{font-size:{opt["heading"]}em}} h2{{font-size:{opt["subheading"]}em}} .verse{{font-size:{opt["verse"]}em}} .pause{{height:{opt["pause"]}em}}'
    files={"style.css":css,"cover.svg":cover(book),"cover.xhtml":page(name,
           '<div><img src="cover.svg" alt="'+e(name)+'"/></div>')}
    links={s["key"]:s["key"]+".xhtml" for s in book["sections"]}
    for s in book["sections"]:
        for i in s["items"]:
            if i["key"]:
                links[i["key"]]=s["key"]+".xhtml#"+i["key"]
    def a(key,text,role=""):
        return f'<a href="{links[key]}" {role}>{text}</a>'
    nav=[]
    expected={}
    for sec in book["sections"]:
        parts=[]
        expected[sec["key"]+".xhtml"]=[]
        nav.append((links[sec["key"]],sec["title"]))
        for i in sec["items"]:
            k=i["kind"]
            tag={"title":"h1","sub":"h2","h":"h2","label":"h3"}.get(k,"p")
            text=e(i["text"]).replace("\n","<br/>")
            if k=="h" and i["key"]:
                nav.append((links[i["key"]],i["text"]))
            for symbol,dest in i.get("notes",{}).items():
                text=text.replace(symbol,a(dest,symbol,'epub:type="noteref"'),1)
            if i["to"]:
                text=a(i["to"],text)
            attr=f' id="{i["key"]}"' if i["key"] else ""
            if k=="note":
                attr+=' epub:type="footnote"'
            parts.append(f'<{tag} class="{k}"{attr}>{text}</{tag}>')
            expected[sec["key"]+".xhtml"].append(i["text"].replace("\n",""))
        if sec["key"]!="contents":
            parts.append('<p class="back">'+a("contents","返回目录")+'</p>')
        files[sec["key"]+".xhtml"]=page(sec["title"],"".join(parts))
    files["nav.xhtml"]=page("导航",'<nav epub:type="toc"><h1>目录</h1><ol>'+
        "".join(f'<li><a href="{url}">{e(text)}</a></li>' for url,text in nav)+'</ol></nav>')
    files["toc.ncx"]=XML+f'<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1"><head><meta name="dtb:uid" content="{identifier}"/></head><docTitle><text>{e(name)}</text></docTitle><navMap>'+''.join(
        f'<navPoint id="p{n}" playOrder="{n}"><navLabel><text>{e(text)}</text></navLabel><content src="{url}"/></navPoint>'
        for n,(url,text) in enumerate(nav,1))+'</navMap></ncx>'
    mime={"ncx":"application/x-dtbncx+xml","xhtml":"application/xhtml+xml","css":"text/css","svg":"image/svg+xml"}
    ids={f:"f"+str(n) for n,f in enumerate(files)}
    manifest=[]
    for f in files:
        props={"nav.xhtml":' properties="nav"',"cover.svg":' properties="cover-image"'}.get(f,"")
        manifest.append(f'<item id="{ids[f]}" href="{f}" media-type="{mime[f.split(".")[-1]]}"{props}/>')
    order=["cover.xhtml",*[links[s["key"]] for s in book["sections"]]]
    spine="".join(f'<itemref idref="{ids[f]}"/>' for f in order)
    stamp=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    files["book.opf"]=XML+f'''<package xmlns="http://www.idpf.org/2007/opf" unique-identifier="uid" version="3.0">
<metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="uid">{identifier}</dc:identifier>
<dc:title>{e(name)}</dc:title><dc:creator>{e(book["author"])}</dc:creator><dc:language>zh-CN</dc:language>
<meta property="dcterms:modified">{stamp}</meta><meta name="cover" content="{ids["cover.svg"]}"/></metadata>
<manifest>{"".join(manifest)}</manifest><spine toc="{ids["toc.ncx"]}">{spine}</spine></package>'''
    with ZipFile(target,"x",compression=ZIP_DEFLATED) as z:
        z.writestr("mimetype","application/epub+zip",compress_type=ZIP_STORED)
        z.writestr("META-INF/container.xml",XML+'<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container" version="1.0"><rootfiles><rootfile full-path="EPUB/book.opf" media-type="application/oebps-package+xml"/></rootfiles></container>')
        for f,t in files.items():
            z.writestr("EPUB/"+f,t)
    stats=verify(target,order,expected,nav)
    return dict(summary=stats,spine=order,navigation=nav)


def verify(path,order,expected,nav):
    with ZipFile(path) as z:
        first=z.infolist()[0]
        if first.filename!="mimetype" or first.compress_type or z.read("mimetype")!=b"application/epub+zip" or z.testzip():
            raise ValueError("EPUB 容器不完整")
        opf=ET.fromstring(z.read(ET.fromstring(z.read("META-INF/container.xml")).find(".//{*}rootfile").get("full-path")))
        files={x.get("id"):x.get("href") for x in opf.find("{*}manifest")}
        if [files[x.get("idref")] for x in opf.find("{*}spine")]!=order:
            raise ValueError("阅读顺序不符")
        anchors={}
        targets=[]
        for f in files.values():
            raw=z.read("EPUB/"+f)
            anchors[f]=set()
            if f.endswith(".css"):
                continue
            root=ET.fromstring(raw)
            for x in root.iter():
                if x.get("id"):
                    if x.get("id") in anchors[f]:
                        raise ValueError("重复锚点")
                    anchors[f].add(x.get("id"))
                if x.get("href") or x.get("src"):
                    targets.append(x.get("href") or x.get("src"))
            if f in expected:
                texts=["".join(i.itertext()) for i in root.find("{*}body") if i.get("class")!="back"]
                if texts!=expected[f]:
                    raise ValueError("EPUB 正文回读异常 "+f)
            if f=="nav.xhtml" and [(x.get("href"),x.text) for x in root.iter() if x.tag.endswith("}a")]!=nav:
                raise ValueError("EPUB 导航不符")
            if f=="toc.ncx" and [x.get("src") for x in root.findall(".//{*}content")]!=[url for url,_ in nav]:
                raise ValueError("NCX 不符")
        for url in targets:
            file,_,key=url.partition("#")
            if file not in anchors or key and key not in anchors[file]:
                raise ValueError("无效链接 "+url)
    return dict(documents=len(order),navigation=len(nav),links=len(targets),text_verified=True)
