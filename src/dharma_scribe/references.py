"""Reference import, exact citation lookup and explicit many-to-many lesson links."""
from collections import defaultdict
from pathlib import Path
import posixpath
import re
from urllib.parse import unquote
import xml.etree.ElementTree as ET
import zipfile

from .artifacts import Run, read_rows, write


def normalize(text):
    return "".join(text.split())


def epub(path):
    # Only read spine documents in memory. Never extract files or follow external links.
    with zipfile.ZipFile(path) as z:
        def xml(name):
            if z.getinfo(name).file_size > 32*1024*1024:
                raise ValueError("EPUB 单章超过 32 MiB")
            return ET.fromstring(z.read(name))
        opf = xml("META-INF/container.xml").find(".//{*}rootfile").attrib["full-path"]
        package = xml(opf)
        items = {e.get("id"):e.get("href") for e in package.findall(".//{*}item")}
        for ref in package.findall(".//{*}itemref"):
            href = unquote(items[ref.attrib["idref"]].split("#")[0])
            name = posixpath.normpath(posixpath.join(posixpath.dirname(opf), href))
            chapter = xml(name)
            for i, e in enumerate(chapter.iter(), 1):
                if e.tag.rsplit("}",1)[-1] not in ("p","h1","h2","h3","h4","h5","h6","li"):
                    continue
                text = "".join(e.itertext()).strip()
                if text:
                    yield dict(text=text, anchor=f"{name}#{e.get('id') or 'node-'+str(i)}")


def paragraphs(path):
    ext = path.suffix.lower()
    if ext == ".csv":
        for r in read_rows(path):
            yield dict(id=r.get("id") or r.get("段落ID"), text=r.get("text") or r.get("段落原文含注号"),
                       page=r.get("page") or r.get("书页起"), page_end=r.get("page_end") or r.get("书页止"),
                       pdf_page=r.get("pdf_page") or r.get("PDF页起"), pdf_end=r.get("pdf_end") or r.get("PDF页止"),
                       section=r.get("section") or r.get("所在科判ID"), original_lesson=r.get("原讲义课次"),
                       note=r.get("note") or r.get("原注"))
    elif ext == ".epub":
        try:
            yield from epub(path)
        except (zipfile.BadZipFile, ET.ParseError, AttributeError, KeyError) as e:
            raise ValueError(f"EPUB 结构异常 {path.name}") from e
    elif ext in (".txt", ".md"):
        page = pdf = None
        for n, line in enumerate(path.read_text("utf-8-sig").splitlines(),1):
            match = re.fullmatch(r"〔书页\s*(\d+)\s*·\s*PDF\s*(\d+)〕", line.strip())
            if match:
                page, pdf = match.groups()
            elif line.strip():
                yield dict(text=line.strip(), page=page, pdf_page=pdf, line=n)
    else:
        raise ValueError("支持 CSV、TXT、MD、EPUB")


def build(course, source=None, outline=None, verses=None, links=None):
    run = Run(course, "references")
    src = source or run.root/"sources/references"
    paths = [src] if src.is_file() else sorted(p for p in src.rglob("*") if p.is_file()
             and p.suffix.lower() in (".md",".txt",".csv",".epub") and not p.name.startswith("._")
             and p.resolve() not in {x.resolve() for x in (outline,verses,links) if x})
    if not paths:
        raise ValueError("没有可导入的文献")
    paras, sections, units = {}, {}, {}
    by_text = defaultdict(list)
    for path in paths:
        run.record(path)
        name = path.name if src.is_file() else path.relative_to(src).as_posix()
        for i, row in enumerate(paragraphs(path), 1):
            pid = row.get("id") or f"{name}:{i}"
            if pid in paras or not row.get("text"):
                raise ValueError(f"段落编号重复或无正文 {pid}")
            row.update(id=pid, source=name, ordinal=i)
            paras[pid] = row
            by_text[normalize(row["text"])].append(pid)
    if not paras:
        raise ValueError("文献为空")
    if outline:
        for r in read_rows(run.record(outline)):
            key = r.get("id") or r.get("科判ID")
            if not key or key in sections:
                raise ValueError("科判编号空缺或重复")
            sections[key] = dict(id=key, parent=r.get("parent") or r.get("上级ID"),
                                 title=r.get("title") or r.get("本级标题"),
                                 path=r.get("path") or r.get("完整路径"))
        for key in sections:
            seen = set()
            parent = key
            while parent:
                if parent in seen or parent not in sections:
                    run.issue("outline_parent", section=key, parent=parent)
                    break
                seen.add(parent)
                parent = sections[parent]["parent"]
        for p in paras.values():
            if p.get("section") and p["section"] not in sections:
                run.issue("paragraph_section", paragraph=p["id"])
    if verses:
        for r in read_rows(run.record(verses)):
            uid = r.get("id") or r.get("文本编号")
            if not uid or uid in units:
                raise ValueError("原颂编号空缺或重复")
            text = r.get("text") or r.get("原文") or ""
            section = r.get("section") or r.get("科判ID")
            pid = r.get("paragraph") or r.get("引文段落ID")
            candidates = by_text.get(normalize(text), [])
            if not pid and len(candidates)==1:
                pid = candidates[0]
            if pid not in paras:
                run.issue("unresolved", unit=uid, candidates=candidates)
            elif text and pid not in candidates:
                run.issue("variant", unit=uid, paragraph=pid)
            if section and sections and section not in sections:
                run.issue("unknown_section", unit=uid, section=section)
            units[uid] = dict(id=uid, section=section, paragraph=pid, text=text,
                              page=r.get("page") or r.get("底本书页"), pdf_page=r.get("底本PDF页") or r.get("pdf_page"))
    lessons = {r["id"]:[] for r in run.cfg["lessons"]}
    assigned = set()
    if links:
        for r in read_rows(run.record(links)):
            lesson = r.get("lesson") or r.get("讲次")
            uid = r.get("unit") or r.get("编号")
            if lesson not in lessons and lesson and lesson.isdigit():
                options = [k for k in lessons if k.isdigit() and int(k)==int(lesson)]
                if len(options)==1:
                    lesson = options[0]
            if run.cfg["lessons"] and lesson not in lessons or not lesson:
                run.issue("unknown_lesson", lesson=lesson, unit=uid)
                continue
            group = lessons.setdefault(lesson, [])
            if not uid:
                continue
            if uid not in units or uid in group:
                run.issue("invalid_link", lesson=lesson, unit=uid)
            else:
                group.append(uid)
                assigned.add(uid)
    for uid in units.keys()-assigned:
        run.issue("unassigned_unit", unit=uid)
    notes = defaultdict(list)
    for pid, paragraph in paras.items():
        for number in re.findall(r"原注\s*(\d+)", paragraph.get("note") or ""):
            notes["原注" + number].append(pid)
    write(run.path/"references.json",dict(paragraphs=paras, sections=sections, units=units,
                                          lessons=lessons, notes=notes, course_id=run.cfg["course_id"]))
    return run.finish(paragraphs=len(paras), sections=len(sections), units=len(units),
                      links=sum(map(len,lessons.values())), lessons=len(lessons))
