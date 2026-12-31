"""Measured lines, facing margins and named anchors for local PDF proofs."""
from pathlib import Path
import re
import struct
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics as fm
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.units import mm
from reportlab.lib.colors import HexColor
from pypdf import PdfReader

INK="#152a28"
LIGHT="#64716b"
ACCENT="#28554f"
OPEN="（「《【“‘〈『〔("
CLOSE="）。，、：；！？》〉”’」』】〕,.!?;:)…①②③④"


def rights(path):
    with path.open("rb") as f:
        start=0
        if f.read(4)==b"ttcf":
            f.seek(12)
            start=struct.unpack(">I",f.read(4))[0]
        f.seek(start+4)
        count=struct.unpack(">H",f.read(2))[0]
        f.seek(6,1)
        for _ in range(count):
            key,_,offset,_=struct.unpack(">4sIII",f.read(16))
            if key==b"OS/2":
                f.seek(offset+8)
                return struct.unpack(">H",f.read(2))[0]
    raise ValueError("字体没有可核验的嵌入标记")


def register(fonts,base,out):
    names={}
    for role in ("body","heading","verse","small"):
        item=fonts.get(role,fonts.get("body",{}))
        path=base/item.get("path","")
        if not path.is_file():
            raise ValueError("字体不可用 "+role)
        if item.get("embedding")!="subset" or not item.get("basis","").strip():
            raise ValueError("未明确允许嵌入子集 "+role)
        out.record(path)
        token=out.inputs[str(path.resolve())]
        if token!=item.get("sha256") or rights(path) not in (0,4,8,12):
            raise ValueError("字体摘要或嵌入权限不符 "+role)
        name="Local"+token[:16]
        if name not in fm.getRegisteredFontNames():
            fm.registerFont(TTFont(name,str(path)))
        names[role]=name
    return names


def wrap(text,font,size,width,indent=0):
    rows=[]
    for line in text.split("\n"):
        while line:
            space=width-(indent if not rows else 0)
            n=0
            for char in line:
                space-=fm.stringWidth(char,font,size)
                if space<-.01:
                    break
                n+=1
            if not n:
                raise ValueError("版心过窄")
            if n<len(line):
                while n>1 and (line[n-1] in OPEN or line[n] in CLOSE):
                    n-=1
                if len(line)-n==1 and n>4:
                    n-=2
                    while n>1 and (line[n-1] in OPEN or line[n] in CLOSE):
                        n-=1
            rows.append(line[:n])
            line=line[n:]
    return rows


class Layout:
    def __init__(self,book,opt,fonts):
        self.book,self.opt,self.fonts=book,opt,fonts
        self.W,self.H=opt["width"]*mm,opt["height"]*mm
        self.width=self.W-mm*(opt["inner"]+opt["outer"])
        self.height=self.H-mm*(opt["top"]+opt["bottom"])
        self.s=opt["size"]
        self.line=opt["leading"]
        if self.width<self.s*9 or self.height<self.line*6 or self.line<self.s*1.1 or min(
                opt["top"],opt["bottom"])*mm<self.s*2:
            raise ValueError("页边距、行距或版心过小")
        self.pages=[[]]
        self.head=[""]
        self.marks={"cover":1}
        self.outline=[("cover",book["title"],0)]
        self.splits=[]
        self.y=0

    def new(self):
        self.pages.append([])
        self.head.append(self.sec["title"])
        self.y=0

    def format(self,item):
        k=item["kind"]
        s,l=self.s,self.line
        role="body"
        pad=indent=0
        before=.13*l
        if k in ("title","h","sub","label"):
            size=self.opt["heading"] if k=="title" else self.opt["subheading"]
            role,s="heading",s*size
            l=s*1.54
            before=.55*self.line
        elif k=="verse":
            role,s="verse",s*self.opt["verse"]
            l=s*1.52
            pad=.45*s
        elif k=="path":
            role,s="heading",s*.83
            l=1.42*s
            before=self.line*.65
        elif k=="p":
            indent=2*s
        elif k=="quote":
            role="verse"
            pad=.9*s
            before=.42*l
        elif k=="med":
            before=.45*l
        elif k in ("note","notice","credit"):
            role="small" if k=="credit" else "body"
            s*=.89
            l=s*1.64
            before=.35*self.line
        elif k=="entry":
            s*=.91
            l=1.69*s
            before=.38*l
        elif k=="pause":
            return [],self.line*self.opt["pause"],0
        reserve=s*(7 if item.get("shortcut") else 3) if k=="entry" else 0
        font=self.fonts[role]
        lines=wrap(item["text"],font,s,self.width-2*pad-reserve,indent)
        rows=[]
        for n,text in enumerate(lines):
            x=pad+(indent if n==0 else 0)
            if k=="verse":
                x=(self.width-fm.stringWidth(text,font,s))/2
            rows.append(dict(x=x,text=text,role=role,size=s,kind=k,to=item["to"],
                       notes=item.get("notes",{}),last=n==len(lines)-1,shortcut=item.get("shortcut")))
        return rows,l,before

    def layout(self):
        for sec in self.book["sections"]:
            self.sec=sec
            self.new()
            self.marks[sec["key"]]=len(self.pages)
            self.outline.append((sec["key"],sec["title"],0))
            items=[]
            for item in sec["items"]:
                if item["kind"]=="shortcut":
                    items[-1]["shortcut"]=item["to"]
                else:
                    items.append(item.copy())
            shapes=[self.format(i) for i in items]
            for idx,(item,(rows,leading,before)) in enumerate(zip(items,shapes)):
                k=item["kind"]
                if not rows:
                    next_rows,step,gap=shapes[idx+1] if idx+1<len(shapes) else ([],0,0)
                    if self.y+leading+gap+min(2,len(next_rows))*step>self.height+.01:
                        self.new()
                    self.y+=min(leading,self.height-2*self.line)
                    self.marks[item["key"]]=len(self.pages)
                    continue
                keep=len(rows) if k not in ("quote","p","med","note") else min(2,len(rows))
                needed=keep*leading
                if k in ("h","label","path","title","sub"):
                    for other,(ls,step,gap) in zip(items[idx+1:],shapes[idx+1:]):
                        if other["kind"] in ("path","label","verse","credit","sub"):
                            needed+=len(ls)*step+gap
                            if other["kind"]=="verse":
                                break
                        else:
                            needed+=min(2,len(ls))*step+gap
                            break
                if k in ("med","h") and any(t["kind"]=="pause" for t in items[idx+1:idx+4]):
                    cluster=len(rows)*leading
                    for other,(ls,step,gap) in zip(items[idx+1:],shapes[idx+1:]):
                        if other["kind"] not in ("med","pause"):
                            break
                        cluster+=step*max(1,len(ls))+gap
                    if cluster<=self.height:
                        needed=max(needed,cluster)
                if self.y and self.y+needed+before>self.height+.01 and self.pages[-1]:
                    self.new()
                if self.y and self.pages[-1]:
                    self.y+=before
                if item["key"]:
                    self.marks[item["key"]]=len(self.pages)
                    if k=="h":
                        self.outline.append((item["key"],item["text"],1))
                while rows:
                    cap=int((self.height-self.y+.01)/leading)
                    if cap<=0:
                        raise ValueError("无法容纳正文，请调整版式")
                    if len(rows)>cap:
                        if cap>2 and len(rows)-cap==1:
                            cap-=1
                        for j in range(cap,max(1,cap-3),-1):
                            if rows[j-1]["text"][-1] in "。！？”；" and len(rows)-j>=2:
                                cap=j
                                break
                    for r in rows[:cap]:
                        r["y"]=self.y+leading*.5+r["size"]*.32
                        self.pages[-1].append(r)
                        self.y+=leading
                    if cap<len(rows):
                        self.splits.append(dict(page=len(self.pages),key=item["key"],kind=k,
                                end=rows[cap-1]["text"][-12:],start=rows[cap]["text"][:12]))
                        self.new()
                    rows=rows[cap:]
        return self


def landscape(c,w,h):
    c.setStrokeColor(HexColor("#947345"))
    c.setLineWidth(.7)
    for y in (.075,.92):
        c.line(.09*w,h*y,.91*w,h*y)
    c.circle(w*.5,h*.342,w*.105,stroke=1,fill=0)
    for shade,points in [
        ("#d6dfd6",[(0,.24),(.21,.295),(.31,.275),(.46,.349),(.64,.285),(.74,.303),(1,.23)]),
        ("#a0b8ad",[(0,.225),(.22,.26),(.38,.223),(.64,.303),(.8,.26),(1,.245)]),
        ("#54786f",[(0,.255),(.26,.222),(.44,.183),(.58,.211),(.79,.23),(1,.264)]),
        ("#204a43",[(0,.20),(.18,.21),(.43,.164),(.61,.182),(.78,.211),(1,.223)])]:
        p=c.beginPath()
        p.moveTo(.09*w,.121*h)
        for x,y in points:
            p.lineTo((.09+.82*x)*w,y*h)
        p.lineTo(.91*w,.121*h)
        p.close()
        c.setFillColor(HexColor(shade))
        c.drawPath(p,stroke=0,fill=1)


def render(path,layout):
    book=layout.book
    W,H=layout.W,layout.H
    c=canvas.Canvas(str(path),pagesize=(W,H),invariant=1,initialFontName=layout.fonts["body"])
    c.setTitle(book["title"]+" · "+book["subtitle"])
    c.setAuthor(book["author"])
    c.setCreator("Dharma Scribe")
    c.setSubject(book["stamp"])
    expected=[]
    targets=[]
    positions=[]
    missing=set()
    def draw(x,y,text,role,size,where="left",color=INK,to=""):
        font=layout.fonts[role]
        missing.update(ch for ch in text if ord(ch) not in fm.getFont(font).face.charWidths)
        width=fm.stringWidth(text,font,size)
        x-=width*{"left":0,"right":1,"center":.5}[where]
        if x<-.01 or x+width>W+.01 or y-size*.3<0 or y+size>H:
            raise ValueError(f"版面越界，第{n}页")
        c.setFillColor(HexColor(color))
        c.setFont(font,size)
        c.drawString(x,y,text)
        expected[-1].append(text)
        if to:
            jump(to,x,y,width,size)
    def jump(to,x,y,width,size):
        c.linkRect("",to,(x,y-size*.23,x+width,y+size*.85),relative=0,thickness=0)
        targets[-1].append(layout.marks[to])
    for n,rows in enumerate(layout.pages,1):
        expected.append([])
        targets.append([])
        for key,page in layout.marks.items():
            if page==n:
                c.bookmarkPage(key)
        if n==1:
            landscape(c,W,H)
            for y,text,scale,role in [(.723,book["title"],.084,"body"),(.61,book["subtitle"],.048,"verse"),
                                      (.514,book["author"],.034,"small"),(.095,book["stamp"],.026,"small")]:
                size=min(W*scale,W*.79/max(1,len(text)))
                draw(W/2,H*y,text,role,size,"center",INK,"contents")
        else:
            if not rows:
                raise ValueError("空白页")
            left=mm*layout.opt["inner" if n%2 or layout.opt["binding"]=="single" else "outer"]
            right=left+layout.width
            top=H-mm*layout.opt["top"]
            hsize=min(9,layout.s*.7)
            name=layout.head[n-1]
            while fm.stringWidth(name,layout.fonts["small"],hsize)>layout.width*.72:
                name=name[:-1]
            draw(left,top+(H-top)*.42,name,"small",hsize,color=LIGHT,to="contents")
            draw(right,top+(H-top)*.42,"目录","small",hsize,"right",LIGHT,"contents")
            c.setStrokeColor(HexColor("#94aaa3"))
            c.setLineWidth(.44)
            c.line(left,top+(H-top)*.26,right,top+(H-top)*.26)
            prev=0
            for r in rows:
                text,role,size=r["text"],r["role"],r["size"]
                y=top-r["y"]
                x=left+r["x"]
                width=fm.stringWidth(text,layout.fonts[role],size)
                if x<left-.02 or x+width>right+.02 or r["y"]-size*.86<prev-.05 or r["y"]+size*.16>layout.height+.1:
                    raise ValueError(f"正文边界或行间距异常，第{n}页")
                prev=r["y"]+size*.16
                color=ACCENT if role=="heading" else INK
                draw(x,y,text,role,size,color=color,to=r["to"])
                for marker,key in r["notes"].items():
                    if marker in text:
                        x0=x+fm.stringWidth(text.split(marker)[0],layout.fonts[role],size)
                        jump(key,x0,y,size,size)
                if r["kind"]=="entry" and r["last"]:
                    dest=r["to"]
                    draw(right,y,str(layout.marks[dest]),"small",size,"right",ACCENT,dest)
                    if r["shortcut"]:
                        dest=r["shortcut"]
                        draw(right-3*size,y,"禅修 "+str(layout.marks[dest]),"small",size*.82,"right",ACCENT,dest)
            draw(right if n%2 else left,layout.opt["bottom"]*mm*.42,str(n),"body",hsize,
                 "right" if n%2 else "left")
            positions.append(dict(page=n,left=left,right=right,lines=len(rows),bottom=top-prev))
        c.showPage()
    if missing:
        raise ValueError("缺字 "+"".join(sorted(missing))[:80])
    for key,title,level in layout.outline:
        c.addOutlineEntry(title,key,level=level,closed=False)
    c.save()
    return expected,targets,positions


def verify(target,layout,expected,targets):
    reader=PdfReader(target)
    if len(reader.pages)!=len(expected):
        raise ValueError("PDF 页数不符")
    pages={p.indirect_reference.idnum:n for n,p in enumerate(reader.pages,1)}
    seen=set()
    def clean(text):
        return re.sub(r"\s","",text)
    for n,(p,lines,dests) in enumerate(zip(reader.pages,expected,targets),1):
        if abs(float(p.mediabox.width)-layout.W)>.01 or abs(float(p.mediabox.height)-layout.H)>.01:
            raise ValueError("纸型不符")
        if clean(p.extract_text())!=clean("".join(lines)):
            raise ValueError(f"PDF 回读不符，第{n}页")
        actual=[]
        for obj in p.get("/Annots",[]):
            link=obj.get_object()
            x,y,r,t=map(float,link["/Rect"])
            if not (0<=x<r<=layout.W+.01 and 0<=y<t<=layout.H+.01):
                raise ValueError("链接超出版心")
            actual.append(pages[link["/Dest"][0].idnum])
        if actual!=dests:
            raise ValueError("跳转错误")
        for ref in p["/Resources"]["/Font"].values():
            if ref.idnum in seen:
                continue
            seen.add(ref.idnum)
            font=ref.get_object()
            if "/ToUnicode" not in font or "/FontFile2" not in font["/FontDescriptor"]:
                raise ValueError("字体未嵌入或缺 Unicode 映射")
    def tree(items):
        for i in items:
            if isinstance(i,list):
                yield from tree(i)
            else:
                yield (i.title,reader.get_destination_page_number(i)+1)
    if list(tree(reader.outline))!=[(text,layout.marks[key]) for key,text,_ in layout.outline]:
        raise ValueError("书签异常")
    return len(seen)


def build(target,model,options,fonts,base,out):
    layout=Layout(model,options,register(fonts,base,out)).layout()
    expected,targets,positions=render(target,layout)
    count=verify(target,layout,expected,targets)
    return dict(summary=dict(pages=len(expected),links=sum(map(len,targets)),bookmarks=len(layout.outline),
                             embedded_subsets=count,text_verified=True,splits=len(layout.splits)),
                targets=targets,anchors=layout.marks,geometry=positions,splits=layout.splits)
