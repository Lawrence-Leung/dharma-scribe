"""Loopback-only review API. Candidate text never reaches a locked blind client."""
from difflib import SequenceMatcher
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
import json
import sqlite3
import re
import webbrowser

from .store import connect, state, save, export, dec
from ..artifacts import load
from ..project import read_config
from ..asr.planning import wave_data,stream
from ..asr.engine import decode_wav


def differences(base,text):
    left,right="".join(base.split()),"".join(text.split())
    return [[left[a:b] if op=="delete" else right[j:k],op] for op,a,b,j,k in
            SequenceMatcher(None,left,right,autojunk=False).get_opcodes()]


class Desk:
    def __init__(self,course,collation,mode="compare",desk="main",references=None,profiles=None,manuscript=None,validation=None):
        self.course,self.mode,self.desk=course,mode,desk
        config=read_config(course)
        self.title=config["title"]+(" · 虚构演练" if config.get("synthetic") else "")
        meta=load(collation/"manifest.json")["summary"]
        self.refs=load(references) if references else {}
        if any(v.get("course_id")!=config["course_id"] for v in [meta,self.refs] if v):
            raise ValueError("课程与核对资料不一致")
        self.profiles=profiles or config.get("review_profiles") or list(meta["profiles"])
        if not set(self.profiles)<=set(meta["profiles"]):
            raise ValueError("配置名不存在")
        self.questions={}
        self.reading={}
        if validation and not manuscript:
            raise ValueError("校验结果需配合 --manuscript 使用")
        if manuscript and not meta.get("precheck"):
            raise ValueError("需要指定含预校勘建议的核对目录")
        self.advice={}
        self.pending={}
        if mode!="blind" and meta.get("precheck"):
            self.advice=load(collation/"suggestions.json")
            self.pending={uid:s["reasons"] for uid,s in self.advice.items() if s["reasons"]}
            if manuscript:
                book=load(manuscript/"manifest.json")["summary"]
                if (book["course_id"]!=config["course_id"] or Path(book["collation"])!=collation.resolve()
                        or book["desk"] and book["desk"]!=desk):
                    raise ValueError("整理稿与核听资料不符")
                self.pending=load(manuscript/"queue.json")
                for ch in book["chapters"]:
                    if not re.fullmatch(r"lesson-\d+",ch["key"]):
                        raise ValueError("底稿文件名异常")
                    chapter=load(manuscript/(ch["key"]+".json"))
                    for b in chapter["blocks"]:
                        for uid in b["ids"]:
                            self.reading.setdefault(uid,[]).append(
                                {key:b[key] for key in ("number","text","hits")})
                if validation:
                    checked=load(validation/"manifest.json")["summary"]
                    if (checked["course_id"]!=config["course_id"] or
                            Path(checked["manuscript"])!=manuscript.resolve()):
                        raise ValueError("校验报告与底稿不符")
                    self.questions=load(validation/"questions.json")
        self.items={}
        self.tracks={}
        queued={k for e in load(collation/"review.json") for k in e["ids"]}
        for group in load(collation/"aligned.json"):
            for p in group["parts"]:
                uid=p["id"]
                if uid in self.items:
                    raise ValueError("重复片段")
                self.items[uid]=(p,group)
                self.tracks.setdefault(p["audio"],[]).append(uid)
        if not self.items:
            raise ValueError("没有片段")
        if mode=="blind":
            with self.db() as db:
                if any(dec(d).get("mode")!="blind" for d, in db.execute(
                        "SELECT draft FROM notes WHERE draft IS NOT NULL AND final IS NULL")):
                    raise ValueError("含校勘草稿，请使用新的 --desk 开启独立盲听")
        self.queued=queued
        with self.db():
            pass

    def db(self):
        return connect(self.course,self.desk)

    def listing(self):
        with self.db() as db:
            notes={u:(dec(f),bool(d)) for u,f,d in db.execute("SELECT uid,final,draft FROM notes")}
        rows=[]
        for uid,(p,g) in self.items.items():
            final,draft=notes.get(uid,(None,False))
            row=dict(id=uid,audio=p["audio"],done=bool(final),draft=draft,
                     flag=bool(final and final["flag"]=="存疑"))
            if self.mode!="blind":
                row.update(citation=uid in self.questions,editorial=uid in self.pending and (not final or row["flag"] or
                           "修订依据已变化" in self.pending[uid]),priority=g["priority"],queued=uid in self.queued,
                           sample="一致段抽查" in g["labels"])
            rows.append(row)
        return dict(title=self.title,mode=self.mode,rows=rows)

    def detail(self,uid):
        p,g=self.items[uid]
        with self.db() as db:
            note=state(db,uid)
            history=[dict(rev=r,at=t,action=a) for r,t,a in db.execute(
                "SELECT rev,at,action FROM history WHERE uid=? ORDER BY seq DESC LIMIT 15",(uid,))]
        result=dict(id=uid,audio=p["audio"],start=p["start"]/16000,end=p["end"]/16000,
                    note=note,history=history,locked=self.mode=="blind" and not note["final"])
        if result["locked"]:
            if note["draft"] and note["draft"].get("mode")!="blind":
                raise ValueError("该段已有校勘草稿，请使用独立盲听库")
            return result
        if uid in self.advice:
            s=self.advice[uid]
            result["advice"]={k:s[k] for k in ("original","proposed","hits","changes","reasons","variants")}
            result["advice"].update(pending=self.pending.get(uid,[]),
                                    reading=self.reading.get(uid,[]),questions=self.questions.get(uid,[]))
        drafts=g["drafts"]
        first=next((drafts[k]["text"] for k in self.profiles if k in drafts),"")
        result["drafts"]=[dict(name=k,text=drafts[k]["text"],diff=differences(first,drafts[k]["text"]))
                          if k in drafts else dict(name=k,text=None,diff=[]) for k in self.profiles]
        result.update(labels=g["labels"],window=g["ids"],priority=g["priority"])
        lesson=p.get("lesson") or p["audio"].split("-")[0]
        result["refs"]=[dict(id=k,**{f:v.get(f) for f in ("text","page","section")})
                        for k in self.refs.get("lessons",{}).get(lesson,[])
                        if (v:=self.refs["units"].get(k))]
        result["context"]=[]
        if self.mode!="blind":
            track=self.tracks[p["audio"]]
            pos=track.index(uid)
            for i in (pos-1,pos+1):
                if 0<=i<len(track):
                    k=track[i]
                    ctx=self.items[k][1]["drafts"]
                    result["context"].append(dict(id=k,side="前" if i<pos else "后",
                        text=next((ctx[n]["text"] for n in self.profiles if n in ctx),"")))
        return result

    def update(self,body):
        uid=body["id"]
        if uid not in self.items:
            raise ValueError("片段不存在")
        with self.db() as db:
            return save(db,uid,body["rev"],body["action"],body["values"],self.mode)

    def audio(self,uid):
        data=wave_data(self.items[uid][0])
        decode_wav(data)
        return data


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def reply(self,body,status=200,kind="application/json; charset=utf-8",span=None):
        if not isinstance(body,bytes):
            body=json.dumps(body,ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type",kind)
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Content-Security-Policy","default-src 'self'; frame-ancestors 'none'; base-uri 'none'")
        if kind=="audio/wav":
            self.send_header("Accept-Ranges","bytes")
        if span:
            self.send_header("Content-Range",span)
        self.send_header("Content-Length",str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def dispatch(self):
        desk=self.server.desk
        authority=f"127.0.0.1:{self.server.server_port}"
        if self.headers.get("Host")!=authority:
            return self.reply({"error":"仅限本机"},403)
        url=urlsplit(self.path)
        if self.command=="POST":
            if self.headers.get("Origin")!="http://"+authority or self.headers.get_content_type()!="application/json":
                return self.reply({"error":"请求来源无效"},403)
            length=int(self.headers.get("Content-Length","0"))
            if not 0<length<=1024*1024:
                raise ValueError("请求长度异常")
            body=json.loads(self.rfile.read(length))
            if url.path=="/save":
                return self.reply(desk.update(body))
            if url.path=="/export":
                return self.reply(export(desk.course,desk.desk))
        elif url.path in ("/","/desk.js","/desk.css"):
            filename,mime={"/":("index.html","text/html"),"/desk.js":("desk.js","text/javascript"),
                           "/desk.css":("desk.css","text/css")}[url.path]
            return self.reply(Path(__file__).with_name(filename).read_bytes(),kind=mime+"; charset=utf-8")
        elif url.path=="/list":
            return self.reply(desk.listing())
        elif url.path in ("/item","/audio"):
            uid=parse_qs(url.query)["id"][0]
            if url.path=="/item":
                return self.reply(desk.detail(uid))
            data=desk.audio(uid)
            header=self.headers.get("Range")
            if header:
                match=re.fullmatch(r"bytes=(\d+)-(\d*)",header)
                if not match:
                    return self.reply({},416)
                a=int(match[1])
                b=min(len(data)-1,int(match[2]) if match[2] else len(data)-1)
                if a>b:
                    return self.reply({},416)
                return self.reply(data[a:b+1],206,"audio/wav",f"bytes {a}-{b}/{len(data)}")
            return self.reply(data,kind="audio/wav")
        self.reply({"error":"路径不存在"},404)

    def do_GET(self):
        try:
            self.dispatch()
        except (BrokenPipeError,ConnectionResetError):
            pass
        except (OSError,ValueError,KeyError,TypeError,RuntimeError,sqlite3.Error) as e:
            self.reply({"error":str(e)},400)

    do_POST=do_GET


def make_server(desk,port=0):
    server=ThreadingHTTPServer(("127.0.0.1",port),Handler)
    server.desk=desk
    return server


def serve(port=8765,open_browser=False,**kwargs):
    with make_server(Desk(**kwargs),port) as server:
        url=f"http://127.0.0.1:{server.server_port}/"
        print(url,flush=True)
        if open_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        finally:
            stream.cache_clear()
