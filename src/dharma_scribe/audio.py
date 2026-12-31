"""Audio inventory. All positions are half-open 16 kHz mono sample intervals."""
from collections import defaultdict
from pathlib import Path
import hashlib
import io
import os
import re
import shutil
import subprocess
import wave

from .artifacts import Run, load, read_rows, sha, write

SR = 16000


def decoder():
    return shutil.which(os.getenv("DHARMA_SCRIBE_FFMPEG") or "ffmpeg")


def decode(path, exe):
    # Read native sample rate before the output stream. Count actual decoded frames,
    # since container metadata may include MP3 padding or an estimated duration.
    proc = subprocess.run([exe, "-nostdin", "-hide_banner", "-nostats", "-xerror",
                           "-protocol_whitelist", "file,pipe", "-i", str(path),
                           "-map", "0:a:0", "-ar", str(SR), "-ac", "1", "-f", "s16le", "pipe:1"],
                          capture_output=True)
    info = proc.stderr.decode("utf8", errors="replace")
    match = re.search(r"Audio: [^\r\n]*?(\d+) Hz", info.split("Output #")[0])
    if proc.returncode or not match or not proc.stdout or len(proc.stdout) % 2:
        raise ValueError(info.strip()[-350:] or "empty stream")
    return int(match[1]), proc.stdout


def boundaries(pcm, target, threshold=-45):
    """Choose low-energy 20 ms frames. Preserve silence and avoid short tails."""
    import numpy as np
    signal = np.frombuffer(pcm, dtype="<i2")
    hop = SR // 50
    n = len(signal)
    # Compute in blocks so a long recording needs only one PCM buffer.
    energy = []
    block = hop * 5000
    for pos in range(0, n - n % hop, block):
        samples = signal[pos:min(pos+block, n-n % hop)].reshape(-1, hop).astype("f") / 32768
        energy.extend(np.mean(samples*samples, axis=1))
    power = np.array(energy)
    start = 0
    aim = round(target * 50)
    while n - start > (aim + aim//2) * hop:
        center = start//hop + aim
        left = center - aim//3
        right = min(center + aim//3, len(power)-aim//3)
        frames = np.arange(left, right)
        smoothed = np.convolve(power[left-3:right+3], np.ones(7)/7, mode="valid")
        score = np.maximum(threshold, 10*np.log10(smoothed+1e-12))
        end = int(frames[np.argmin(score + abs(frames-center)/50)]) * hop
        yield start, end
        start = end
    if n:
        yield start, n


def wav_bytes(pcm):
    out = io.BytesIO()
    with wave.open(out, "wb") as handle:
        handle.setparams((1, 2, SR, 0, "NONE", "not compressed"))
        handle.writeframes(pcm)
    return out.getvalue()


def read_timeline(path):
    old = defaultdict(list)
    seen = set()
    for r in read_rows(path) if path.suffix.lower() == ".csv" else load(path):
        if "录音ID" in r:
            r = dict(audio=r["录音ID"], id=r["片段ID"], start=int(r["起样本"]),
                     end=int(r["止样本不含"]), wav_sha256=r["WAV_SHA256"])
        parts = old[r["audio"]]
        if (r["id"] in seen or r["start"] != (parts[-1]["end"] if parts else 0)
                or r["end"] <= r["start"] or not r.get("wav_sha256")):
            raise ValueError("旧时间轴重复、缺口、乱序或无校验值")
        seen.add(r["id"])
        parts.append(r)
    if not seen:
        raise ValueError("旧时间轴为空")
    return old


def timeline(audio, pcm, intervals, pad, clips=None, prior=None):
    result = []
    for i, (a, b) in enumerate(intervals):
        left, right = max(0, a-pad), min(len(pcm)//2, b+pad)
        if prior:
            left = prior[i].get("clip_start", a)
            right = prior[i].get("clip_end", b)
        if not 0 <= left <= a < b <= right <= len(pcm)//2:
            raise ValueError("切片越界")
        data = wav_bytes(memoryview(pcm)[2*left:2*right])
        digest = hashlib.sha256(data).hexdigest()
        uid = prior[i]["id"] if prior else f"{audio}-{a}-{b}"
        if prior and digest != prior[i]["wav_sha256"]:
            raise ValueError(f"切片哈希不符 {uid}")
        part = dict(audio=audio, id=uid, start=a, end=b, start_ms=a/16, end_ms=b/16,
                    clip_start=left, clip_end=right, wav_sha256=digest)
        if clips:
            part["file"] = f"clips/{digest}.wav"
            dest = clips / (digest + ".wav")
            if not dest.exists():
                with dest.open("xb") as f:
                    f.write(data)
        result.append(part)
    if not result or result[-1]["end"] != len(pcm)//2:
        raise ValueError("时间轴未覆盖原音")
    return result


def differences(old, new):
    j = 0
    for part in old:
        while new[j]["end"] <= part["start"]:
            j += 1
        related = []
        k = j
        while k < len(new) and new[k]["start"] < part["end"]:
            related.append(new[k]["id"])
            k += 1
        exact = (part["start"], part["end"]) == (new[j]["start"], new[j]["end"])
        yield dict(old=part["id"], new=related, same_interval=exact,
                   reusable=exact and part["wav_sha256"] == new[j]["wav_sha256"])


def identify(path, tracks):
    # Prefer an explicit lesson marker or leading number. Dates are not lesson IDs.
    stem = re.sub(r"(?<!\d)(?:19|20)\d{2}[-年.]?\d{1,2}[-月.]?\d{1,2}日?", "", path.stem)
    match = re.search(r"(?i)(?:第|lesson|^L)?(?<!\d)(\d{1,3})(?!\d)", stem)
    if not match:
        return {}
    kinds = [k for k in tracks if k.casefold() in path.as_posix().casefold()]
    track = tracks[0] if len(tracks) == 1 else kinds[0] if len(kinds) == 1 else None
    return dict(lesson=match[1].zfill(2), track=track)


def inventory(course, source=None, mapping=None, baseline=None, target=17, overlap=0, clips=False):
    if not 2 <= target <= 180 or not 0 <= overlap <= target*250:
        raise ValueError("目标时长 2–180 秒，每侧上下文不超过目标的四分之一")
    exe = decoder()
    if not exe:
        raise ValueError("请配置 DHARMA_SCRIBE_FFMPEG 或在 PATH 安装 FFmpeg")
    try:
        import numpy
    except ImportError as exc:
        raise ValueError("分段需要安装 audio 依赖组") from exc
    run = Run(course, "audio")
    src = (source or run.root / "sources/audio").resolve()
    if not src.is_dir() or run.path.is_relative_to(src):
        raise ValueError("音频目录不存在或包含输出目录")
    if mapping is None and (run.root/"configs/mapping.json").exists():
        mapping = run.root/"configs/mapping.json"
    overrides = load(run.record(mapping)) if mapping else {}
    previous = read_timeline(run.record(baseline)) if baseline else {}
    lessons = {r["id"]: r.get("tracks", run.cfg["tracks"]) for r in run.cfg["lessons"]}
    tracks = run.cfg["tracks"] or list(dict.fromkeys(k for group in lessons.values() for k in group)) or ["talk"]
    if len(lessons) != len(run.cfg["lessons"]):
        raise ValueError("课程讲次标识重复")
    pairs = defaultdict(dict)
    files, parts, alternative, changes = [], [], [], []
    used, hashes, ids = set(), {}, set()
    paths = sorted((p for p in src.rglob("*") if p.is_file() and not p.name.startswith("._")
                    and p.suffix.lower() in (".wav", ".mp3")),
                   key=lambda p: [int(s) if s.isdigit() else s.casefold()
                                  for s in re.split(r"(\d+)",p.relative_to(src).as_posix())])
    if not paths:
        run.issue("empty")
    if clips:
        (run.path / "clips").mkdir()
    for path in paths:
        rel = path.relative_to(src).as_posix()
        entry = dict(path=rel)
        files.append(entry)
        meta = overrides.get(rel, identify(Path(rel), tracks))
        lesson, track = meta.get("lesson"), meta.get("track")
        if rel not in overrides and lesson and lessons and lesson not in lessons:
            choices = [k for k in lessons if re.fullmatch(r"[Ll]?\d+", k)
                       and int(k.lstrip("Ll")) == int(lesson)]
            if len(choices) == 1:
                lesson = choices[0]
        audio = meta.get("id") or f"{lesson}-{track}"
        entry.update(lesson=lesson, track=track, id=audio, manual=rel in overrides)
        try:
            digest = sha(path)
            entry["sha256"] = digest
            if digest in hashes:
                run.issue("duplicate", path=rel, other=hashes[digest])
            hashes[digest] = rel
            rate, pcm = decode(path, exe)
            entry.update(rate=rate, samples=len(pcm)//2, seconds=len(pcm)/(2*SR),
                         pcm_sha256=hashlib.sha256(pcm).hexdigest())
        except (OSError, ValueError) as exc:
            run.issue("decode", path=rel, reason=str(exc))
            continue
        if not lesson or (lessons and lesson not in lessons) or track not in (lessons.get(lesson) or tracks):
            run.issue("unassigned", path=rel)
            continue
        if audio in ids or track in pairs[lesson]:
            run.issue("conflict", path=rel)
            continue
        ids.add(audio)
        pairs[lesson][track] = audio
        prior = previous.get(audio)
        if baseline and not prior:
            run.issue("missing_baseline", audio=audio)
            continue
        try:
            if prior:
                restored = timeline(audio, pcm, [(r["start"], r["end"]) for r in prior], 0,
                                    run.path/"clips" if clips else None, prior)
                used.add(audio)
            computed = timeline(audio, pcm, boundaries(pcm, target), overlap*16,
                                run.path/"clips" if clips and not prior else None)
            if prior:
                changes.extend(differences(restored, computed))
                alternative.extend(computed)
            parts.extend(restored if prior else computed)
        except ValueError as exc:
            run.issue("timeline", audio=audio, reason=str(exc))
    for key in set(overrides) - {r["path"] for r in files}:
        run.issue("missing_file", path=key)
    for key in set(previous)-used:
        run.issue("unused_baseline", audio=key)
    for lesson in lessons or pairs:
        for track in lessons.get(lesson) or tracks:
            if track not in pairs[lesson]:
                run.issue("missing_track", lesson=lesson, track=track)
    for track in set(r.get("track") for r in files if r.get("track")):
        ordered = [r for r in files if r.get("track")==track and r.get("lesson") in pairs]
        rank = {k:i for i,k in enumerate(lessons or sorted(pairs, key=lambda k: (not k.isdigit(), int(k) if k.isdigit() else k)))}
        if any(rank.get(a["lesson"],0)>rank.get(b["lesson"],0) for a,b in zip(ordered,ordered[1:])):
            run.issue("order", track=track)
    for name, obj in (("inventory",files), ("pairs",pairs), ("segments",parts)):
        write(run.path / (name+".json"), obj)
    if baseline:
        write(run.path/"candidate.json", alternative)
        write(run.path/"diff.json", changes)
    from .presets import snapshot
    settings=snapshot(run.root,"audio",target=target,overlap=overlap,clips=clips)
    return run.finish(settings=settings,clips=clips,files=len(files), lessons=len(pairs), segments=len(parts), source=str(src),
                      rate=SR, units="samples [start,end)", target_seconds=target,
                      context_ms_each_side=overlap, strategy="energy-v1",
                      primary="baseline" if baseline else "energy-v1", candidate=len(alternative),
                      reusable=sum(row["reusable"] for row in changes))
