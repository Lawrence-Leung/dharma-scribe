"""Explicit synthetic exercise. Reject any other WAV, even in a demo workspace."""
from hashlib import sha256
from .audio import wav_bytes

EXAMPLES={"L01":(2200,["雨点落在窗台上。","雨点落在窗台上"]),
          "L02":(3100,["雨停了，瓦片还在滴水。","雨停了，瓦片还在低水。"])}


def tone(lesson):
    duration=EXAMPLES[lesson][0]
    period=32 if lesson=="L01" else 40
    cycle=b"".join((20*(abs(n-period//2)-period//4)).to_bytes(2,"little",signed=True) for n in range(period))
    return wav_bytes(cycle*(duration*16//period))


def write_demo(root):
    folder=root/"sources/demo-audio"
    folder.mkdir()
    for lesson in EXAMPLES:
        with (folder/(lesson+".wav")).open("xb") as f:
            f.write(tone(lesson))


def verify(cfg,parts):
    if cfg.get("synthetic")!="rain-v1" or not parts:
        raise ValueError("仅限内置虚构课程使用模拟识别")
    for part in parts:
        lid=part["lesson"]
        if (lid not in EXAMPLES or part["track"]!="talk" or part["start"]!=0 or
                part["end"]!=EXAMPLES[lid][0]*16 or part["wav_sha256"]!=sha256(tone(lid)).hexdigest()):
            raise ValueError("模拟输入与内置测试信号不符")


def infer(part,key,data):
    if data!=tone(part["lesson"]):
        raise ValueError("请勿对真实录音使用模拟识别")
    text=EXAMPLES[part["lesson"]][1][int(key=="para")]
    return dict(raw=dict(text=text),seconds=0.0,peak_mib=0,simulated=True)
