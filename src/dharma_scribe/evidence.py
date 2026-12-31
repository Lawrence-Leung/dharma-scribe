"""Local evidence search. A text match is never an editorial decision."""
from collections import defaultdict
import csv
import re

from .artifacts import load, write
from .collation import safe
from .evaluation import normalize

DEFAULTS = dict(verse_lines=False,punctuation=True, repetition=False, fillers=[], addresses={},
                pause="〔停顿〕", chant="〔藏语念诵〕", join=180, profile=None,
                headings={"course":"课程辅导","meditation":"禅修指导"})
QUOTES = re.compile("[“”「」『』《》\"‘’]")


def table(path, headers, rows):
    with path.open("x", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        for row in rows:
            writer.writerow([safe(v) for v in row])


def policy(config):
    unknown = config.keys() - DEFAULTS.keys()
    if unknown:
        raise ValueError(f"未知整理参数 {unknown}")
    rules = DEFAULTS | config
    if any(type(rules[k]) is not bool for k in ("punctuation","repetition","verse_lines")):
        raise ValueError("标点和重复开关须为布尔值")
    if not isinstance(rules["fillers"],list) or any(
            w not in ("呃","嗯","啊","唔","哦","哎","哈") for w in rules["fillers"]):
        raise ValueError("只允许指定独立语气词")
    if not 0 <= rules["join"] <= 5000:
        raise ValueError("合并上限应为 0–5000 字")
    if not isinstance(rules["chant"],str) or not rules["chant"] or not isinstance(rules["pause"],str):
        raise ValueError("请检查停顿和念诵标记")
    if not isinstance(rules["addresses"],dict) or any(
            not a or not b for a,b in rules["addresses"].items()):
        raise ValueError("称谓对照不能为空")
    return rules


def polish(text, rules):
    changes = []
    if QUOTES.search(text):
        return text, changes
    def apply(pattern, replacement, label):
        nonlocal text
        updated = re.sub(pattern, replacement, text)
        if updated != text:
            changes.append(label)
            text = updated
    if rules["punctuation"]:
        apply(r"([，。；、])\1+", r"\1", "合并重复标点")
        apply(r"(?<=[一-鿿]),(?=[一-鿿])", "，", "中文逗号")
    if rules["repetition"]:
        apply(r"呃{2,}", "呃", "连续犹豫声")
        apply(r"(?<![一-鿿])(那个|就是|那么|呃|嗯)(?:，?\1)+(?=[，。]|$)",r"\1","口头重复")
    for word in rules["fillers"]:
        if word=="呃":
            apply(r"^呃(?=[一-鿿])", "", "句首犹豫声")
        apply(r"(^|[，。！？])"+re.escape(word)+"，", r"\1", "独立语气词")
    # Address variants need contextual review. Never rewrite a quotation or title.
    return text, changes


class Search:
    def __init__(self, refs, books, glossary):
        self.index = defaultdict(list)
        self.docs = []
        self.short = []
        self.terms = glossary
        for key, kind in [("units","原颂"),("paragraphs","讲义")]:
            for uid, row in refs.get(key,{}).items():
                page = row.get("page")
                self.add(kind, uid + (f" · 第{page}页" if page else ""), row["text"])
        for row in books:
            if not all(row.get(k) for k in ("title","locator","text")):
                raise ValueError("参考书缺书名、位置或文字")
            self.add("参考书", row["title"]+" · "+row["locator"], row["text"])

    def add(self, kind, location, text):
        n = len(self.docs)
        key = normalize(text)
        self.docs.append((kind,location,text,key))
        if kind=="原颂" and 2<=len(key)<6:
            self.short.append((n,key))
        for i in range(len(key)-5):
            self.index[key[i:i+6]].append((n,i))

    def find(self, lesson, texts):
        best = {}
        for query in sorted(set(map(normalize,texts))):
            for n,key in self.short:
                if key in query:
                    kind,loc,text,_ = self.docs[n]
                    best[n] = (len(key),dict(kind=kind,location=loc,match=key,excerpt=text))
            for i in range(len(query)-5):
                for n,j in self.index.get(query[i:i+6],()):
                    kind,loc,text,key = self.docs[n]
                    if i and j and query[i-1]==key[j-1]:
                        continue
                    size = 6
                    while i+size<len(query) and j+size<len(key) and query[i+size]==key[j+size]:
                        size += 1
                    if size > best.get(n,(0,))[0]:
                        best[n] = (size,dict(kind=kind,location=loc,match=key[j:j+size],
                                           excerpt=text if len(text)<=150 else key[max(0,j-18):j+size+18]))
        counts = defaultdict(int)
        hits = []
        for n in sorted(best,key=lambda n:(-best[n][0],n)):
            h = best[n][1]
            if counts[h["kind"]] < 3:
                hits.append(h)
                counts[h["kind"]] += 1
        terms = defaultdict(dict)
        for e in self.terms:
            for scope in e["scopes"]:
                if scope in ("*",lesson) and e["status"] in ("confirmed","exclude"):
                    terms[e["term"]][scope] = e
        for term,scopes in terms.items():
            entry = scopes.get(lesson,scopes.get("*"))
            if entry["status"]!="confirmed":
                continue
            for w in [term,*entry["aliases"]]:
                if w and any(w in t for t in texts):
                    hits.append(dict(kind="确认词表",location=f'{entry["source"]} · {entry["file"]}#{entry["line"]}',
                                     match=w,excerpt=term))
        return hits


def describe(hits):
    return "\n".join(f'{h["kind"]} · {h["location"]} · {h["match"]} → {h["excerpt"]}' for h in hits)


def suggest(out, groups, references, glossary, books, editorial):
    refs = load(out.record(references)) if references else {}
    if references and refs["course_id"] != out.cfg["course_id"]:
        raise ValueError("参考资料课程不符")
    terms = []
    if glossary:
        if load(out.record(glossary/"manifest.json"))["summary"]["course_id"] != out.cfg["course_id"]:
            raise ValueError("词表课程不符")
        terms = load(out.record(glossary/"evidence.json"))
    local = out.root/"configs/editorial.json"
    editorial = editorial or (local if local.exists() else None)
    if editorial==local:
        from .presets import resolve
        out.record(editorial)
        rules = policy(resolve(out.root,"editorial")["effective"])
    else:
        rules = policy(load(out.record(editorial)) if editorial else {})
    books = load(out.record(books)) if books else []
    search = Search(refs,books,terms)
    write(out.path/"materials.json", dict(refs=refs,books=books,terms=terms,rules=rules))
    if rules["profile"] and not any(rules["profile"] in g["drafts"] for g in groups):
        raise ValueError("预校勘配置不存在")
    suggestions = {}
    for group in groups:
        drafts = {k:d["text"] for k,d in group["drafts"].items()}
        profile = rules["profile"] or next(iter(drafts),None)
        for p in group["parts"]:
            lesson,_,track = p["audio"].partition("-")
            lesson,track = p.get("lesson") or lesson,p.get("track") or track
            original = drafts.get(profile,"") if len(group["parts"])==1 else ""
            hits = search.find(lesson,list(drafts.values()))
            reasons = set(group["labels"])-{"标点或格式","一致段抽查"}
            if not normalize(original):
                reasons.add("无独立底稿")
            if len(group["parts"])>1:
                reasons.add("共同窗口须分段")
            if QUOTES.search("".join(drafts.values())):
                reasons.add("引语边界")
            variants = dict(group.get("suspects",{}))
            for h in hits:
                if h["kind"]=="确认词表" and h["match"]!=h["excerpt"]:
                    variants[h["match"]]=h["excerpt"]
                if h["kind"] in ("参考书","原颂"):
                    reasons.add("引文核对")
            for address,target in rules["addresses"].items():
                if address in original:
                    variants[address]=target
                    reasons.add("称谓依语境")
            if variants.keys()-rules["addresses"].keys():
                reasons.add("术语异写")
            if reasons-{"口语","其他字词","同音候选"}:
                proposed,changes=original,[]
            else:
                proposed,changes=polish(original,rules)
            suggestions[p["id"]]=dict(lesson=lesson,track=track,source=p,profile=profile,
                original=original,proposed=proposed,changes=changes,reasons=sorted(reasons),
                variants=variants,hits=hits)
    write(out.path/"suggestions.json",suggestions)
    table(out.path/"suggestions.csv",["片段","音轨","起毫秒","止毫秒","原稿","建议稿","规则","待裁定","异写候选","出处"],
          ([uid,s["source"]["audio"],s["source"]["start"]/16,s["source"]["end"]/16,
            s["original"],s["proposed"],"、".join(s["changes"]),"、".join(s["reasons"]),
            str(s["variants"]),describe(s["hits"])] for uid,s in suggestions.items()))
    return dict(precheck=len(suggestions),pending=sum(bool(s["reasons"]) for s in suggestions.values()))
