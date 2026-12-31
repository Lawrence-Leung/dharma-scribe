"""Create a course in an empty directory. Never repair or merge existing data."""
import json
from . import PROJECT_SCHEMA
from pathlib import Path
from uuid import uuid4

FOLDERS = ("configs", "sources/audio", "sources/references", "indexes", "glossary",
           "runs", "review", "manuscript", "dist", "reports")
CONFIG = "project.yaml"


def check_location(root: Path) -> None:
    for parent in (root, *root.parents):
        if (parent / "src/dharma_scribe").is_dir() and (parent / "pyproject.toml").is_file():
            raise ValueError("课程必须保存在软件源码目录之外")
        if parent != root and (parent / CONFIG).exists():
            raise ValueError("请勿在另一门课程内新建课程")


def create(target: Path, title: str | None = None, demo: bool = False, preset: str = "blank") -> Path:
    root = target.expanduser().resolve()
    check_location(root)
    if root.exists() and (not root.is_dir() or any(root.iterdir())):
        raise ValueError("目标不是空目录，已拒绝初始化。请用 doctor 检查已有课程")
    from . import presets
    selected = presets.load_profile(preset)
    if demo and preset=="paired":
        raise ValueError("演示课程仅支持单轨")
    template = "demo.json" if demo else "blank.json"
    path = Path(__file__).parent / "templates/project" / template
    cfg = json.loads(path.read_text(encoding="utf-8"))
    cfg["course_id"] = uuid4().hex
    cfg["profiles"]["preset"] = "single" if demo else preset
    if not demo:
        cfg["tracks"] = selected["tracks"]
    else:
        cfg["synthetic"] = "rain-v1"
    if title is not None:
        if not title.strip():
            raise ValueError("课程名称不能为空")
        cfg["title"] = title.strip()
    elif not demo:
        cfg["title"] = root.name
    root.mkdir(parents=True, exist_ok=True)
    # Claim the directory before creating children. Even concurrent init cannot truncate a file.
    with (root / CONFIG).open("x", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)
        f.write("\n")
    for folder in FOLDERS:
        (root / folder).mkdir(parents=True)
    presets.initialize(root,cfg,demo)
    if demo:
        with (root / "sources/references/demo.md").open("x", encoding="utf-8") as f:
            f.write("# 虚构示例，仅供测试\n\n第一讲　雨点落在窗台上。\n\n第二讲　雨停了，瓦片还在滴水。\n")
        from .simulation import write_demo, EXAMPLES
        write_demo(root)
        with (root / "indexes/demo.json").open("x", encoding="utf-8") as f:
            json.dump([dict(lesson=lid,start_ms=0,end_ms=ms,mock=text)
                       for lid,(ms,text) in EXAMPLES.items()],
                      f, ensure_ascii=False, indent=2)
    return root


def read_config(root: Path) -> dict:
    data = json.loads((root / CONFIG).read_text(encoding="utf-8-sig"))
    if (not isinstance(data, dict) or type(data.get("schema_version")) is not int
            or data["schema_version"] != PROJECT_SCHEMA):
        raise ValueError("配置格式或版本不支持")
    for key in ("course_id", "title"):
        if not isinstance(data.get(key), str) or not data[key].strip():
            raise ValueError(f"缺少 {key}")
    for key, kind in (("lessons", list), ("tracks", list), ("languages", list), ("profiles", dict)):
        if not isinstance(data.get(key), kind):
            raise ValueError(f"配置字段错误 {key}")
    return data
