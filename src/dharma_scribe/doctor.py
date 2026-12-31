"""Read-only offline diagnostics. Optional tools never block core usage."""
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import sys

from .project import FOLDERS, read_config
from .audio import decoder


def gpu():
    tool = shutil.which("nvidia-smi")
    if tool:
        try:
            proc = subprocess.run([tool, "--query-gpu=name", "--format=csv,noheader"],
                                  capture_output=True, text=True, errors="replace", timeout=5)
            if proc.returncode == 0 and proc.stdout.strip():
                return proc.stdout.strip().replace("\n", ", ")
        except (OSError, subprocess.TimeoutExpired):
            pass
    return None


def diagnose(course=None, models=None, fonts=None):
    results = {}

    def record(key, detail, status="OK"):
        results[key] = dict(status=status, detail=detail)

    record("python", sys.version.split()[0])
    isolated = sys.prefix != sys.base_prefix or (Path(sys.prefix)/"conda-meta").is_dir()
    record("environment", "venv 或 Conda" if isolated else "建议使用独立环境",
           "OK" if isolated else "WARN")
    if course is not None:
        course = course.expanduser().resolve()
        try:
            read_config(course)
            record("config", "课程配置可读")
        except (OSError, ValueError) as exc:
            record("config", str(exc), "ERROR")
        invalid = []
        for name in (".", *FOLDERS):
            path = course / name
            mode = os.R_OK | os.X_OK
            if not name.startswith("sources/"):
                mode |= os.W_OK
            if not path.is_dir() or not os.access(path, mode):
                invalid.append(name)
        record("directories", "缺失或权限不足 " + ", ".join(invalid) if invalid else
               "目录与访问权限初检通过（未试写）", "ERROR" if invalid else "OK")
    missing = []
    if not decoder():
        missing.append("ffmpeg")
    if not importlib.util.find_spec("numpy"):
        missing.append("numpy")
    record("audio", "缺少 " + ", ".join(missing) + "，清点和分段不可用"
           if missing else "已定位 ffmpeg 和 numpy", "WARN" if missing else "OK")
    device = gpu()
    record("devices", f"CPU × {os.cpu_count()}，" +
           (f"{device}，未测试推理" if device else "未检出 NVIDIA 设备，GPU 加速待核"),
           "OK" if device else "WARN")
    for group, modules in (("asr", ("funasr", "torch", "torchaudio", "soundfile", "numpy", "transformers")),
                           ("publishing", ("reportlab", "pypdf"))):
        absent = [name for name in modules if importlib.util.find_spec(name) is None]
        record(group, f"缺少 {', '.join(absent)}，后续 {group} 功能受限" if absent else
               "发现可选模块，未加载", "WARN" if absent else "OK")
    if models is None and os.getenv("DHARMA_SCRIBE_MODELS"):
        models = Path(os.environ["DHARMA_SCRIBE_MODELS"])
    weights = {".pt", ".pth", ".safetensors", ".onnx", ".bin", ".ckpt"}
    try:
        found = models and models.expanduser().is_dir() and any(
            p.suffix.lower() in weights and p.is_file() and p.stat().st_size > 0
            for p in models.expanduser().rglob("*"))
        record("models", "发现候选权重，未校验版本或完整性" if found else
               "未配置或未发现权重，无法本地转写", "OK" if found else "WARN")
    except OSError as exc:
        record("models", f"无法检查模型 {exc}", "WARN")
    if fonts is None:
        if os.name == "nt":
            system = os.getenv("WINDIR") or os.getenv("SystemRoot")
            if not system:
                record("fonts", "无法定位系统字体，请指定 --fonts", "WARN")
                return results
            fonts = Path(system) / "Fonts"
        else:
            fonts = Path("/usr/share/fonts")
    try:
        files = [p.name.lower() for p in fonts.expanduser().rglob("*")
                 if p.suffix.lower() in (".ttf", ".ttc", ".otf") and p.is_file()]
        known = [n for n in files if n.startswith(("simsun", "simhei", "simkai", "simfang",
                                                   "notosanscjk", "notoserifcjk", "sourcehan"))]
        record("fonts", f"发现 {len(known)} 个候选中文字体，未核嵌入许可" if known else
               "未识别常用中文字体，出版前需检查缺字和许可", "OK" if known else "WARN")
    except OSError as exc:
        record("fonts", f"字体目录不可读 {exc}", "WARN")
    return results
