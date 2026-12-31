"""Replay the documented demo commands only, in two new disposable courses."""
import argparse
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import re
import shlex
from threading import Thread
from urllib.request import Request,urlopen
from unittest.mock import patch
from zipfile import ZipFile

from dharma_scribe.artifacts import load,sha,write
from dharma_scribe.cli import main
from dharma_scribe.review import server
from dharma_scribe.workflow import guide

ORDER="project-init reference-index asr-setup asr-benchmark transcribe collate review edit publish".split()
ROOT=Path(__file__).resolve().parents[1]


def require(test,message):
    if not test:
        raise RuntimeError(message)


def lines(text):
    return [line for block in re.findall(r"\x60{3}demo\n(.*?)\n\x60{3}",text,re.S) for line in block.splitlines()]


def call(args,raw=False):
    out=StringIO()
    with redirect_stdout(out):
        code=main(args)
    require(code==0,f"{args[0]} exit {code}: {out.getvalue()[:180]}")
    return out.getvalue() if raw else json.loads(out.getvalue())


def replay(folder,from_guides):
    course=folder/("操作说明" if from_guides else "命令行")
    require(not course.exists(),"演练只接受全新路径")
    if from_guides:
        commands=[line for key in ["scribe",*ORDER] for line in lines(guide("dharma-"+key))]
    else:
        commands=lines((ROOT/"docs/workflow.md").read_text("utf8"))
    status_line,settings_line,*steps=commands
    values={"course":str(course)}
    handoffs=[]
    products={}
    def args(line):
        tokens=shlex.split(line)
        require(tokens[0]=="dharma-scribe","演练只调用本地命令入口")
        return [t.format_map(values) for t in tokens[1:]]
    def observe(point,expected):
        before=call(args(status_line))
        nxt=before["next"]
        require(nxt["action"]==expected,f"{point} expected {expected}, got {nxt}")
        if from_guides:
            require(bool(guide(nxt["guide"])),"没有对应入口")
        handoffs.append(dict(point=point,action=expected,review=before["review"],segment=nxt.get("segment")))
        return before
    def run(line):
        tokens=args(line)
        if tokens[0]=="review" and tokens[1]=="serve":
            return review(tokens)
        result=call(tokens,tokens[0]=="init")
        k=tokens[0]
        if k=="init":
            require(load(course/"project.yaml").get("synthetic")=="rain-v1","禁止对实际课程进行演练")
            call(args(settings_line))
            observe(k,"inventory")
        elif k=="inventory":
            values["audio"]=result["output"]
            require(result["segments"]==2,"段数")
            observe(k,"references")
        elif k=="references":
            values[k]=result["output"]
            observe(k,"glossary")
        elif k=="glossary":
            values[k]=result["output"]
            observe(k,"benchmark")
        elif k=="benchmark":
            values[k]=result["output"]
            if tokens[1]=="prepare":
                observe("sample prepared","resume")
            else:
                require(result["states"]["success"]==3 and result["simulated"],"样本识别")
                observe("sample done","evaluate")
        elif k=="transcribe":
            values["run"]=result["output"]
            require(result["states"]["success"]==2 and result["states"]["pending"]==4,"中断位置")
            products["saved"]=[(sha(f),f.stat().st_mtime_ns) for f in sorted(Path(values["run"]).glob("results/*.json"))]
            observe(k,"resume")
        elif k=="resume":
            require(result["states"]["success"]==6 and result["simulated"],"续跑")
            require(products["saved"]==[(sha(f),f.stat().st_mtime_ns) for f in sorted(Path(values["run"]).glob("results/*.json"))[:2]],"重复计算")
            observe(k,"collate")
        elif k=="collate":
            if "--precheck" not in tokens:
                observe("sample checked","evaluate")
            else:
                values["collation"]=result["output"]
                state=observe(k,"review")
                require(state["next"]["manual"],"未设人工停点")
        elif k=="review":
            values["export"]=result["output"]
            snapshot=str(Path(values["export"])/"review.sqlite3")
            verified=call(["review","verify",str(course),snapshot])
            restored=call(["review","restore",str(course),snapshot,"--desk","recovered"])
            require(verified["files_checked"]==3 and restored["manifest_checked"],"备份清单")
            for field in ("completed","drafts","flagged","history","imports","legacy_history","conflicts"):
                require(result[field]==verified[field]==restored[field],"恢复统计不符 "+field)
            observe("export","edit")
        elif k=="edit":
            values["manuscript"]=result["output"]
            observe(k,"validate")
        elif k=="validate":
            values["validation"]=result["output"]
            observe(k,"publish")
        elif k=="publish":
            values["dist"]=result["output"]
            products["edition"]=result
            observe(k,"complete")

    def review(tokens):
        # Capture the real loopback server, without opening any browser or other application.
        factory=server.make_server
        def launch(desk,port):
            require(desk.course.resolve()==course.resolve() and port==0,"仅可演练隔离的本机端口")
            srv=factory(desk,port)
            actual=srv.serve_forever
            def session():
                worker=Thread(target=actual,daemon=True)
                worker.start()
                try:
                    url=f"http://127.0.0.1:{srv.server_port}"
                    def api(route,payload=None):
                        req=Request(url+route,headers={"Origin":url,"Content-Type":"application/json"},
                                    data=json.dumps(payload).encode() if payload else None)
                        with urlopen(req,timeout=5) as resp:
                            return json.load(resp)
                    first,second=[row["id"] for row in api("/list")["rows"]]
                    require(first.startswith("L01-") and second.startswith("L02-"),"演练片段 ID")
                    state=api("/item?id="+second)["note"]
                    def save(uid,rev,text,action,flag="通过"):
                        api("/save",dict(id=uid,rev=rev,action=action,
                            values=dict(kind="普通话讲解",text=text,flag=flag,who="合成测试")))
                    if state["rev"]==0:
                        save(first,0,"雨点落在窗台上。","submit")
                        save(second,0,"雨停了，瓦片还在滴水。","draft")
                    elif state["draft"]:
                        require(state["draft"]["text"]=="雨停了，瓦片还在滴水。","草稿丢失")
                        save(second,1,state["draft"]["text"],"submit","存疑")
                    else:
                        require(state["final"]["flag"]=="存疑","复评停点")
                        save(second,2,state["final"]["text"],"recheck")
                    products["rows"]=api("/list")["rows"]
                finally:
                    srv.shutdown()
                    worker.join()
            srv.serve_forever=session
            return srv
        for point,expected in (("draft","review"),("flagged","review"),("resolved","edit")):
            with patch.object(server,"make_server",launch):
                call(tokens,raw=True)
            state=observe(point,expected)
            if expected=="review":
                require(state["next"]["manual"] and state["next"]["segment"].startswith("L02-"),"恢复位置")
    for line in steps:
        run(line)
    meta=products["edition"]
    epub=Path(values["dist"])/meta["products"]["epub-reflowable"]["file"]
    with ZipFile(epub) as z:
        docs={n:z.read(n).decode("utf8") for n in z.namelist() if n.endswith("xhtml")}
    evidence=dict(handoffs=handoffs,segments=load(Path(values["audio"])/"segments.json"),review=products["rows"],
                  entries=sorted(docs),outputs={k:sorted(f.relative_to(values[k]).as_posix()
                    for f in Path(values[k]).rglob("*") if f.is_file()) for k in ("collation","export","manuscript","validation","dist")},
                  readings=[sha(p) for p in sorted(Path(values["manuscript"]).glob("lesson-*.md"))],
                  epub_text=docs)
    write(folder/(course.name+".json"),evidence)
    return evidence


def compare(folder):
    folder=folder.resolve()
    folder.mkdir(parents=True,exist_ok=False)
    a=replay(folder,False)
    b=replay(folder,True)
    require(a==b,"两路验收结果不一致")
    report=dict(matches=list(a),segments=len(a["segments"]),handoffs=len(a["handoffs"]),
                review=a["handoffs"][-1]["review"],documents=len(a["entries"]))
    write(folder/"comparison.json",report)
    print(json.dumps(report,ensure_ascii=False))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("folder",type=Path)
    compare(parser.parse_args().folder)
