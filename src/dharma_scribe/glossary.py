"""Keep term evidence separate from effective model prompts."""
from collections import defaultdict
import unicodedata

from .artifacts import Run, load, read_rows, write


def clean(word):
    return unicodedata.normalize("NFC", (word or "").strip())


def build(course, global_file=None, local_file=None, references=None, candidates=False):
    run = Run(course, "glossary")
    global_file = global_file or run.root/"configs/global.csv"
    if not local_file and (run.root/"configs/local.csv").exists():
        local_file = run.root/"configs/local.csv"
    index = load(run.record(references)) if references else {}
    if index and index.get("course_id", run.cfg["course_id"]) != run.cfg["course_id"]:
        raise ValueError("参考索引属于其他课程")
    lessons = {r["id"]:[] for r in run.cfg["lessons"]} or index.get("lessons", {})
    locations = defaultdict(list)
    for lesson, units in index.get("lessons",{}).items():
        for uid in units:
            locations[uid].append(lesson)
    evidence = []
    scopes = defaultdict(dict)
    for path, shared in ((global_file,True),(local_file,False)):
        if not path:
            continue
        for n, row in enumerate(read_rows(run.record(path)),2):
            term = clean(row.get("term") or row.get("词条"))
            if not term:
                raise ValueError(f"{path.name} 第 {n} 行缺词条")
            uid = row.get("unit") or row.get("文本编号")
            lesson = row.get("lesson") or row.get("讲次")
            targets = ["*"] if shared else [lesson] if lesson else locations.get(uid, [])
            state = row.get("status") or "candidate"
            if state not in ("candidate","confirmed","enabled","exclude"):
                raise ValueError(f"{path.name} 第 {n} 行状态无效")
            pid = row.get("paragraph") or row.get("段落ID")
            entry = dict(term=term, status=state, scopes=targets, unit=uid, paragraph=pid,
                         aliases=[clean(w) for w in (row.get("aliases") or "").split("|") if clean(w)],
                         source=row.get("source") or row.get("来源") or path.name, file=path.name, line=n)
            evidence.append(entry)
            if not targets:
                run.issue("no_scope", term=term, unit=uid)
            if index and pid and pid not in index["paragraphs"]:
                anchors = index.get("notes", {}).get(pid, [])
                if len(anchors) != 1 or term not in index["paragraphs"][anchors[0]]["note"]:
                    run.issue("unknown_paragraph", term=term, paragraph=pid)
                    continue
                entry.update(note=pid, paragraph=anchors[0])
            if any(c.isspace() for c in term):
                run.issue("multiword", term=term)
                continue
            for target in targets:
                if not shared and target not in lessons:
                    run.issue("unknown_lesson", term=term, lesson=target)
                    continue
                prev = scopes[target].get(term)
                if prev and prev != state and "exclude" in (prev,state):
                    run.issue("conflict", term=term, scope=target)
                rank = ["candidate","enabled","confirmed","exclude"]
                if not prev or rank.index(prev)<rank.index(state):
                    scopes[target][term] = state
    prompts = {}
    for lesson in ["*", *lessons]:
        effective = dict(scopes["*"])
        for term, state in scopes[lesson].items():
            if state != "candidate" or term not in effective:
                effective[term] = state
        terms = [k for k,v in effective.items() if v in ("confirmed","enabled") or
                 (candidates and v=="candidate")]
        prompts[lesson] = {"nano":{"hotwords":terms}, "seaco":{"hotword":" ".join(terms) or None}}
    write(run.path/"evidence.json", evidence)
    write(run.path/"prompts.json", prompts)
    return run.finish(entries=len(evidence), global_terms=len(prompts["*"]["nano"]["hotwords"]),
                      lessons=len(lessons), include_candidates=candidates)
