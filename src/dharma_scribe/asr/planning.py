"""Freeze the sources, prompts and deterministic benchmark selection before inference."""
from collections import Counter
from functools import lru_cache
import hashlib
import math
from pathlib import Path

from .. import audio
from ..artifacts import load, sha
from .engine import decode_wav
from .models import digest

PROFILES = {"nano-global":"nano", "nano-two":"nano", "seaco-two":"para"}


def under(root, name):
    root = Path(root).resolve()
    path = (root/name).resolve()
    if not path.is_relative_to(root):
        raise ValueError("音频路径越界")
    return path


@lru_cache(maxsize=1)
def stream(path, expected):
    if sha(path) != expected:
        raise ValueError("原音 SHA256 不符")
    exe = audio.decoder()
    if not exe:
        raise ValueError("未提供切片，需要 FFmpeg")
    return audio.decode(path,exe)[1]


def wave_data(part):
    if part["file"]:
        data = Path(part["file"]).read_bytes()
    else:
        pcm = stream(part["source"],part["original_sha256"])
        data = audio.wav_bytes(memoryview(pcm)[2*part["clip_start"]:2*part["clip_end"]])
    if hashlib.sha256(data).hexdigest() != part["wav_sha256"]:
        raise ValueError("切片哈希不符")
    return data


def quality(part):
    import numpy as np
    arr = np.frombuffer(decode_wav(wave_data(part)),dtype="<i2").astype("float32")/32768
    db = round(10*math.log10(1e-12+float((arr*arr).mean())),2)
    return db, "quiet" if db < -38 else "loud" if db > -16 else "normal"


def select(parts, count, seed):
    if not 1 <= count <= len(parts):
        raise ValueError("样本数应在 1 到有效片段数之间")
    # Prefer underrepresented lessons, tracks, levels and term concentrations.
    used = Counter()
    pool = []
    for r in parts:
        labels = tuple(enumerate((r["lesson"],r["track"],r["level"],r["density"])))
        pool.append((r,labels,digest([seed,r["id"]])))
    chosen = []
    while len(chosen) < count:
        i = max(range(len(pool)), key=lambda i: (
            sum(1/(1+used[k]) for k in pool[i][1]),pool[i][2]))
        row, labels, _ = pool.pop(i)
        used.update(labels)
        chosen.append(row)
    return chosen


def segment_prompts(path,ids,base):
    mapping=load(path)
    if not isinstance(mapping,dict) or mapping.keys()!=ids:
        raise ValueError("片段热词须逐一覆盖时间轴，不能增删片段")
    for key,words in mapping.items():
        if (not isinstance(words,list) or words[:len(base)]!=base or
                any(not isinstance(w,str) or not w.strip() for w in words) or len(set(words))!=len(words)):
            raise ValueError(f"片段 {key} 的完整词表应以全局词表起始且无空项或重复项")
    return mapping


def inputs(index, glossary, clips=None, count=None, seed=2026, features=None, segment_terms=None):
    index, glossary = index.resolve(), glossary.resolve()
    meta = load(index/"manifest.json")["summary"]
    terms_meta = load(glossary/"manifest.json")["summary"]
    if meta["course_id"] != terms_meta["course_id"] or meta["issues"] or terms_meta["issues"]:
        raise ValueError("索引与词表课程不一致或仍有待核项")
    prompts = load(glossary/"prompts.json")
    terms = {}
    for name, item in prompts.items():
        words = item["nano"]["hotwords"]
        if (not isinstance(words,list) or not all(isinstance(w,str) and w.strip() for w in words)
                or item["seaco"]["hotword"] != (" ".join(words) or None)):
            raise ValueError("两种模型的热词列表不一致")
        terms[name] = words
    if "*" not in terms:
        raise ValueError("缺少全局词表")
    tracks = {r["id"]:r for r in load(index/"inventory.json")}
    parts = []
    known = set()
    measured = load(features) if features else {}
    for seg in load(index/"segments.json"):
        uid = seg["id"]
        if uid in known:
            raise ValueError("重复片段 ID")
        known.add(uid)
        track = tracks[seg["audio"]]
        lesson = track["lesson"]
        file = None
        if clips:
            file = under(clips,uid+".wav")
        elif seg.get("file"):
            file = under(index,seg["file"])
        row = dict(seg,lesson=lesson, track=track["track"], file=str(file) if file else None,
                   source=str(under(meta["source"],track["path"])), original_sha256=track["sha256"])
        if count is not None:
            if features:
                db = float(measured[uid]["db"])
                density = float(measured[uid]["terms_per_minute"])
                if not math.isfinite(db) or not math.isfinite(density) or density<0:
                    raise ValueError("音质或术语密度值无效")
                level = "quiet" if db < -38 else "loud" if db > -16 else "normal"
            else:
                db,level = quality(row)
                density = len(set(terms.get(lesson,[]))-set(terms["*"]))
            row.update(db=db,level=level,term_score=density,
                       density="none" if not density else "low" if density<5 else "high")
        parts.append(row)
    if not parts or len(parts)!=meta["segments"]:
        raise ValueError("分段数量异常")
    if segment_terms:
        frozen=segment_prompts(segment_terms,known,terms["*"])
        for row in parts:
            row["hotwords"]=frozen[row["id"]]
            if count is not None and not features:
                n=len(row["hotwords"])-len(terms["*"])
                row.update(term_score=n,density="none" if not n else "low" if n<5 else "high")
    if count is not None:
        parts = select(parts,count,seed)
    stream.cache_clear()
    files = [index/"inventory.json",index/"segments.json",glossary/"prompts.json"]
    if segment_terms:
        files.append(segment_terms)
    if features:
        files.append(features)
    return dict(course_id=meta["course_id"],parts=parts,terms=terms,seed=seed,
                inputs={str(f.resolve()):sha(f) for f in files},
                sampling=("provided-db-and-terms-per-minute" if features else
                          "rms-and-segment-term-count" if segment_terms else "rms-and-lesson-term-count") if count is not None else "all")
