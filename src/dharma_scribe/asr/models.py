"""Only download() uses network access. Never replace an existing broken cache."""
from pathlib import Path
import hashlib
import json
import os
import shutil
import tempfile
from urllib.request import urlopen
from urllib.parse import quote, urlencode

from ..artifacts import sha
from ..project import check_location

REGISTRY = json.loads(Path(__file__).with_name("registry.json").read_text("utf8"))
CAPABILITIES = {
    "nano": dict(hotwords="list", timestamps=["timestamps","ctc_timestamps"]),
    "para": dict(hotwords="space separated", timestamps=["timestamp"]),
}
for spec in CAPABILITIES.values():
    spec.update(devices=["cpu","cuda:N"], input="16 kHz mono PCM16 WAV")


def digest(data):
    return hashlib.sha256(json.dumps(data, ensure_ascii=False, sort_keys=True,
                                     allow_nan=False, separators=(",",":")).encode()).hexdigest()


def model_root(path):
    path = path or os.environ.get("DHARMA_SCRIBE_MODELS")
    if not path:
        raise ValueError("请指定 --models 或 DHARMA_SCRIBE_MODELS")
    return Path(path).expanduser().resolve()


def check(path, spec):
    if not path.is_file():
        return "missing"
    if path.stat().st_size != spec["size"]:
        return "size"
    if sha(path) != spec["sha256"]:
        return "sha256"
    return None


def verify(models=None, model="all"):
    root = model_root(models)
    problems = []
    checked = 0
    for key in (REGISTRY if model == "all" else [model]):
        for name, spec in REGISTRY[key]["files"].items():
            path = root/key/name
            error = check(path,spec)
            if error:
                problems.append(dict(model=key, file=name, reason=error))
            checked += 1
    return dict(checked=checked, problems=problems, issues=len(problems))


def download(models=None, model="all", accept_license=False):
    root = model_root(models)
    check_location(root)
    if not accept_license:
        raise ValueError("请阅读 models list 中的模型卡与许可，确认后使用 --accept-license")
    for key in (REGISTRY if model == "all" else [model]):
        entry = REGISTRY[key]
        for name, spec in entry["files"].items():
            path = root/key/name
            if not path.resolve().is_relative_to(root):
                raise ValueError("缓存路径越界")
            if path.exists():
                if check(path,spec):
                    raise ValueError(f"已有文件校验失败，已保留 {path}。请指定空缓存目录")
                continue
            rev = spec["revision"]
            if key=="nano":
                url = entry["url"]+"/resolve/"+rev+"/"+quote(name)
            else:
                url = ("https://modelscope.cn/api/v1/models/"+entry["repository"]+
                       "/repo?"+urlencode(dict(Revision=rev,FilePath=name)))
            path.parent.mkdir(parents=True,exist_ok=True)
            with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
                part = Path(tmp)/"partial"
                with urlopen(url, timeout=120) as response, part.open("xb") as f:
                    shutil.copyfileobj(response,f,1024*1024)
                if check(part,spec):
                    raise ValueError(f"下载校验失败 {name}")
                # Windows rename fails when the destination exists. POSIX rename
                # would overwrite, so publish with an exclusive link there.
                if os.name == "nt":
                    part.rename(path)
                else:
                    os.link(part,path)
    return verify(root,model)


def describe():
    return dict(registry=REGISTRY, capabilities=CAPABILITIES, issues=0)
