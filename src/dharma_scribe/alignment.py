"""Read checked ASR results, align by original audio and half-open sample intervals."""
from bisect import bisect_right
from collections import defaultdict
import json
import sqlite3

from .artifacts import load
from .asr.models import digest
from .asr.jobs import target
from .asr.planning import PROFILES


def from_run(root, run):
    root = root.resolve()
    plan = load(run.record(root/"plan.json"))
    if plan["course_id"] != run.cfg["course_id"]:
        raise ValueError("转写与当前课程不一致")
    parts = plan["parts"]
    streams = {p:dict(family=PROFILES[p], rows=[]) for p in plan["profiles"]}
    uri = (root/"state.sqlite3").as_uri()+"?mode=ro"
    db = sqlite3.connect(uri,uri=True)
    try:
        meta = dict(db.execute("SELECT key,value FROM meta"))
        if digest(plan)!=meta["plan"]:
            raise ValueError("转写计划校验失败")
        tasks = db.execute("SELECT seq,part,profile,state,checksum FROM tasks ORDER BY seq").fetchall()
    finally:
        db.close()
    signature = digest([plan,json.loads(meta.get("env","{}"))])
    for seq,i,profile,state,checksum in tasks:
        part = parts[i]
        if state!="success":
            run.issue("not_ready",seq=seq,state=state)
            continue
        path = target(root,seq)
        try:
            item = load(run.record(path))
            if (item.pop("checksum") != checksum or digest(item)!=checksum
                    or item["fingerprint"]!=digest([signature,profile,i])
                    or item["profile"]!=profile or item["segment"]!=part["id"]
                    or item["wav_sha256"]!=part["wav_sha256"]
                    or not isinstance(item["raw"]["text"],str)):
                raise ValueError("结果与任务不符")
            streams[profile]["rows"].append(dict(id=part["id"],audio=part["audio"],
                 start=part["start"],end=part["end"],text=item["raw"]["text"],seq=seq))
        except (OSError,ValueError,AttributeError,KeyError,TypeError) as e:
            run.issue("invalid_result",seq=seq,reason=str(e))
    return dict(parts=parts,streams=streams,course_id=plan["course_id"])


def interval(row):
    if (not isinstance(row["audio"],str) or not row["audio"]
            or not isinstance(row["start"],int) or not isinstance(row["end"],int)
            or not 0<=row["start"]<row["end"]):
        raise ValueError("无效音轨或样本区间")


def repeated(left, right):
    # A candidate only. Preserve repetition for scoring, especially during recitation.
    for size in range(min(len(left),len(right),120),3,-1):
        if left[-size:] == right[:size]:
            return left[-size:]
    return ""


def align(data, normalize, issue, tolerance=1600):
    if not data["streams"] or not data["parts"]:
        raise ValueError("需要时间轴和至少一个候选配置")
    tracks, known = defaultdict(list), {}
    for part in data["parts"]:
        interval(part)
        uid = part["id"]
        if not isinstance(uid,str) or not uid or uid in known:
            raise ValueError("时间轴 ID 必须为唯一非空字符串")
        known[uid] = part
        tracks[part["audio"]].append(part)
    buckets = defaultdict(lambda: defaultdict(list))
    for name, stream in data["streams"].items():
        if not stream.get("family"):
            raise ValueError("缺模型家族标识")
        for row in stream["rows"]:
            interval(row)
            if not isinstance(row["text"],str):
                raise ValueError("候选文本必须为字符串")
            if row["audio"] not in tracks:
                issue("unknown_audio",profile=name,row=row)
            else:
                buckets[row["audio"]][name].append(row)
    for audio, parts in sorted(tracks.items()):
        parts.sort(key=lambda p:p["start"])
        if any(a["end"]>b["start"] for a,b in zip(parts,parts[1:])):
            raise ValueError("主时间轴不能重叠，请使用不含扩展上下文的主区间")
        ends = [p["end"] for p in parts]
        cuts = set(range(len(parts)))
        flags = defaultdict(set)
        matches = defaultdict(list)
        for name, rows in buckets[audio].items():
            prev = None
            for row in sorted(rows,key=lambda r:(r["start"],r["end"])):
                a,b = row["start"],row["end"]
                i = bisect_right(ends,a)
                hits = []
                while i<len(parts) and parts[i]["start"]<b:
                    part = parts[i]
                    overlap = min(b,part["end"])-max(a,part["start"])
                    if overlap>min(tolerance,(b-a)/4,(part["end"]-part["start"])/4):
                        hits.append(i)
                    i+=1
                if not hits:
                    issue("unmatched",profile=name,row=row)
                    continue
                # A systematic small offset must not merge the whole recording.
                if len(hits)>1:
                    for h in hits:
                        p = parts[h]
                        common = min(b,p["end"])-max(a,p["start"])
                        if common >= 0.8*max(b-a,p["end"]-p["start"]):
                            hits = [h]
                            flags[h].add("时间错位")
                            break
                first,last = hits[0],hits[-1]
                # Merge minimal common windows. Never copy one hypothesis into two references.
                if last!=first:
                    cuts.difference_update(range(first+1,last+1))
                    flags[first].add("切分不同")
                expected = known.get(row.get("id"))
                if expected and (expected["audio"]!=audio or abs(expected["start"]-a)>tolerance
                                 or abs(expected["end"]-b)>tolerance):
                    flags[first].add("时间错位")
                if prev and a-prev[1]<=tolerance:
                    if prev[1]-a>tolerance:
                        flags[first].add("时间重叠")
                    if repeated(prev[2],normalize(row["text"])):
                        flags[first].add("跨段重复")
                        flags[prev[0]].add("跨段重复")
                prev = first,b,normalize(row["text"])
                matches[first].append((name,row))
        edges = sorted(cuts)+[len(parts)]
        for lo,hi in zip(edges,edges[1:]):
            group = parts[lo:hi]
            reasons = set()
            joined = defaultdict(list)
            for i in range(lo,hi):
                reasons.update(flags[i])
                for name,r in matches[i]:
                    joined[name].append(r)
            left,right = group[0]["start"],group[-1]["end"]
            if any(b["start"]-a["end"]>tolerance for a,b in zip(group,group[1:])):
                reasons.add("时间错位")
            drafts = {}
            for name in data["streams"]:
                chunks = joined[name]
                if not chunks:
                    reasons.add("缺稿")
                    continue
                if len(chunks)!=len(group):
                    reasons.add("切分不同")
                if abs(chunks[0]["start"]-left)>tolerance or abs(chunks[-1]["end"]-right)>tolerance:
                    reasons.add("时间错位")
                if any(b["start"]-a["end"]>tolerance for a,b in zip(chunks,chunks[1:])):
                    reasons.add("区间缺口")
                text = "".join(c["text"] for c in chunks)
                drafts[name] = dict(text=text,normalized=normalize(text),chunks=chunks)
            yield dict(ids=[r["id"] for r in group],audio=audio,start=left,end=right,
                       start_ms=left/16,end_ms=right/16,parts=group,drafts=drafts,
                       alignment=sorted(reasons))
