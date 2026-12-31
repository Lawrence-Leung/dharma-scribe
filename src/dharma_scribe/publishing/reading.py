"""One ordered reading model shared by print and digital editions."""
import re


def compose(chapters,cfg,only,proof,options):
    title=cfg["title"]
    subtitle=cfg.get("practice_title","禅修指导") if only else cfg.get("subtitle","辅导讲记")
    author=cfg["author"]
    stamp="内部试读" if proof else "内部学习"
    med=cfg.get("meditation_track","meditation")
    sections=[]
    trace={}
    units={}
    index={}
    labels=cfg.get("labels",{})
    def section(key,text):
        sections.append(dict(key=key,title=text,items=[]))
    def add(kind,text,key="",to="",**extra):
        sections[-1]["items"].append(dict(kind=kind,text=text,key=key,to=to,**extra))
    def lines(u):
        return "\n".join(x for x in re.split("(?<=["+re.escape(options["breaks"])+"])",u)
                         if x) if options["breaks"] else u
    section("intro","编者说明")
    add("title",title)
    add("sub",subtitle)
    for credit in cfg.get("credits",[author]):
        add("credit",credit)
    add("h","编者说明")
    for text in cfg.get("practice_preface" if only else "preface",[]):
        add("p",text)
    add("notice",cfg["notice"])
    add("credit",stamp+"　·　"+cfg["edition"])
    section("contents","目录")
    toc=sections[-1]["items"]
    add("title","目录")
    add("entry","编者说明",to="intro")
    selection=[]
    for n,ch in enumerate(chapters,1):
        blocks=[b for b in ch["blocks"] if not only or b["track"]==med]
        if not blocks:
            if only:
                continue
            raise ValueError("空讲次 "+ch["lesson"])
        lesson=ch["lesson"]
        name=cfg.get("titles",{}).get(lesson,ch["title"])
        selection.append((n,ch,name,blocks))
        for pair in ch["pairs"]:
            uid=pair["id"]
            if uid in units and pair["unit"]["text"]!=units[uid]["text"]:
                raise ValueError("同一编号的所依文本不同")
            units.setdefault(uid,dict(key="v"+str(len(units)+1),text=pair["unit"]["text"]))
            index.setdefault(uid,[]).append((n,name))
    if units and not only:
        section("root",cfg.get("root_title","所依原文"))
        add("title",sections[-1]["title"])
        for uid,u in units.items():
            add("label",labels.get(uid,uid),u["key"],to="l"+str(index[uid][0][0]))
            add("verse",lines(u["text"]))
    for n,ch,name,blocks in selection:
        lid="l"+str(n)
        section(lid,name)
        add("title",name)
        date=cfg.get("dates",{}).get(ch["lesson"])
        if date:
            add("credit",date)
        for pair in ch["pairs"]:
            uid=pair["id"]
            if pair["path"] and not only:
                add("path",pair["path"].replace(" → ","\n"))
            add("label",labels.get(uid,uid),to="" if only else units[uid]["key"])
            add("verse",lines(pair["unit"]["text"]))
        prev=None
        for b in blocks:
            if b["track"]!=prev:
                prev=b["track"]
                add("h",cfg.get("headings",{}).get(prev,prev or b["audio"]),lid+"s"+str(len(sections[-1]["items"])))
            text=b["text"]
            key=lid+"b"+str(b["number"])
            kind="pause" if not text.strip() else "quote" if text.startswith("> ") else "med" if prev==med else "p"
            add(kind,text.removeprefix("> "),key)
            trace[key]=dict(lesson=ch["lesson"],block=b["number"],ids=b["ids"])
        if ch["annotations"] and not only:
            add("h","编注",lid+"notes")
            for j,note in enumerate(ch["annotations"],1):
                ref=next((i for i in sections[-1]["items"] if i["kind"] in ("p","quote") and note[0] in i["text"]),None)
                anchor=lid+"n"+str(j)
                if ref:
                    ref.setdefault("notes",{})[note[0]]=anchor
                add("note",note,anchor,to=ref["key"] if ref else "")
    if index:
        section("index","所依文本与讲次索引")
        add("title",sections[-1]["title"])
        for uid,items in index.items():
            for n,name in items:
                add("entry",labels.get(uid,uid)+"　·　"+name,to="l"+str(n))
    for sec in sections[2:]:
        toc.append(dict(kind="entry",text=sec["title"],key="",to=sec["key"]))
        if not only and sec["key"].startswith("l"):
            for item in sec["items"]:
                if item["kind"]=="h" and item["text"]==cfg.get("headings",{}).get(med,med):
                    toc.append(dict(kind="shortcut",text=item["text"],key="",to=item["key"]))
    return dict(title=title,subtitle=subtitle,author=author,edition=cfg["edition"],stamp=stamp,
                sections=sections,trace=trace,lessons=len(selection),units=len(units))
