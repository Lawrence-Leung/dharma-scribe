"""Diagnostic text comparison. No model-voting or automatic rewriting."""
from collections import Counter, defaultdict
from difflib import SequenceMatcher
import re
import unicodedata


def normalize(text):
    return "".join(c for c in unicodedata.normalize("NFKC",text).lower() if c.isalnum())


def edits(ref, hyp):
    """Exact character Levenshtein. Equal-cost ties: diagonal, deletion, insertion."""
    previous = [(j,0,0,j) for j in range(len(hyp)+1)]
    for i,a in enumerate(ref,1):
        current = [(i,0,i,0)]
        for j,b in enumerate(hyp,1):
            cost,s,d,ins = previous[j-1]
            if a==b:
                current.append((cost,s,d,ins))
            elif cost<=previous[j][0] and cost<=current[-1][0]:
                current.append((cost+1,s+1,d,ins))
            elif previous[j][0]<=current[-1][0]:
                cost,s,d,ins = previous[j]
                current.append((cost+1,s,d+1,ins))
            else:
                cost,s,d,ins = current[-1]
                current.append((cost+1,s,d,ins+1))
        previous = current
    _,s,d,i = previous[-1]
    return dict(S=s,D=d,I=i,N=len(ref))


NEG = re.compile(r"不|没|无|未|非|勿|莫|别|毋|弗|否")
NUM = re.compile(r"\d+|[零〇一二两三四五六七八九十百千万亿]+")
FILLER = re.compile(r"嗯+|呃+|啊+|唉+|就是|那个|那么|呢|呀|吧|嘛|哦")
PUNCT = re.compile(r"[，、：；。？！,.!?;:“”「」『』（）\s]")


class Rules:
    def __init__(self, config):
        self.names = {normalize(s) for s in config.get("names",[]) if normalize(s)}
        self.aliases = {normalize(k):normalize(v) for k,v in config.get("suspect",{}).items()
                        if normalize(k) and normalize(v)}
        self.names.update(self.aliases.values())
        self.homophones = [{normalize(v) for v in group} for group in config.get("homophones",[])]
        self.quotes = defaultdict(set)
        for text in config.get("quotes",[]):
            for line in PUNCT.split(text):
                key = normalize(line)
                if len(key)>=4:
                    self.quotes[key[:2]].add(key)

    def citations(self, t):
        return {s for i in range(len(t)-3) for s in self.quotes.get(t[i:i+2],())
                if t.startswith(s,i)}

    def compare(self, a, b):
        left,right = normalize(a),normalize(b)
        if left==right:
            return dict(labels=[] if a==b else ["标点或格式"],changes=[])
        labels = set()
        changes = []
        if NEG.findall(left)!=NEG.findall(right):
            labels.add("否定词")
        if NUM.findall(left)!=NUM.findall(right):
            labels.add("数字")
        names = sorted(s for s in self.names if left.count(s)!=right.count(s))
        if names:
            labels.add("专名")
        lines = sorted(self.citations(left)^self.citations(right))
        if lines:
            labels.add("引文")
        if FILLER.sub("",left)==FILLER.sub("",right):
            labels.add("口语")
        for group in self.homophones:
            if any(x in left and x not in right for x in group) and any(
                    y in right and y not in left for y in group):
                labels.add("同音候选")
        for op,i,j,k,m in SequenceMatcher(None,left,right,autojunk=False).get_opcodes():
            if op=="equal":
                continue
            x,y = left[i:j],right[k:m]
            changes.append(dict(left=x,right=y,at=[i,k]))
            if op in ("insert","delete") and max(len(x),len(y))>=6:
                labels.add("疑似漏句")
        if min(len(left),len(right))==0:
            labels.add("单稿空白")
        return dict(labels=sorted(labels or {"其他字词"}),changes=changes,names=names,quotes=lines)


def references(rows, ids):
    """One effective reference per ID. Separate views never add to the primary denominator."""
    result = {}
    for row in rows:
        uid = row["id"]
        if uid not in ids:
            raise ValueError(f"参考稿 ID 未在时间轴中找到 {uid}")
        if uid in result and result[uid]!=row:
            raise ValueError(f"参考稿冲突，需先裁定 {uid}")
        result[uid] = row
    return result


def score(groups, refs, rules, profiles):
    totals = defaultdict(Counter)
    samples, examples = [], []
    excluded = Counter()
    for group in groups:
        rows = [refs.get(k) for k in group["ids"]]
        if not all(rows):
            if any(rows):
                excluded["参考不全"]+=1
            continue
        if not all(r.get("score",True) and normalize(r["text"]) for r in rows):
            excluded["参考不计分"]+=1
            continue
        scopes = set.intersection(*(set(r.get("groups",[])) for r in rows))
        for name in profiles:
            draft = group["drafts"].get(name)
            if draft is None:
                excluded[f"{name} 缺稿"]+=1
                continue
            for scope in ["all",*sorted(scopes-{"all"})]:
                text = "".join(r.get("versions",{}).get(scope,r["text"]) for r in rows)
                gold = normalize(text)
                if not gold:
                    continue
                counts = edits(gold,draft["normalized"])
                totals[scope,name].update(counts)
                totals[scope,name].update(windows=1,segments=len(rows))
                key = dict(ids=group["ids"],audio=group["audio"],start_ms=group["start_ms"],
                           end_ms=group["end_ms"],profile=name,scope=scope)
                samples.append(dict(**key,**counts))
                if scope=="all" and any(counts[c] for c in "SDI"):
                    detail = rules.compare(text,draft["text"])
                    labels = set(detail["labels"])
                    for tag in ("专名","引文"):
                        if tag in labels:
                            examples.append(dict(**key,category=tag,reference=text,
                                                 hypothesis=draft["text"],detail=detail))
    metrics = {}
    for (scope,name),c in totals.items():
        metrics.setdefault(scope,{})[name] = dict(c,cer=(c["S"]+c["D"]+c["I"])/c["N"])
    return dict(metrics=metrics,excluded=excluded),samples,examples
