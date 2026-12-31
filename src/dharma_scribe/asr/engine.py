"""FunASR adapters. Third-party modules are imported only on demand."""
import os
import sys
import io
import time
import wave
import re
from contextlib import redirect_stdout


def offline():
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", MODELSCOPE_OFFLINE="1",
                      HF_HUB_DISABLE_TELEMETRY="1", TOKENIZERS_PARALLELISM="false")


def decode_wav(data):
    with wave.open(io.BytesIO(data),"rb") as f:
        if (f.getnchannels(), f.getframerate(), f.getsampwidth()) != (1,16000,2):
            raise ValueError("需要 16 kHz 单声道 PCM16 WAV")
        pcm = f.readframes(f.getnframes())
        if not pcm or len(pcm) != f.getnframes()*2:
            raise ValueError("WAV 为空或不完整")
        return pcm


class Engine:
    def __init__(self, key, folder, device):
        offline()
        if not re.fullmatch(r"cpu|cuda:\d+",device):
            raise ValueError("设备必须为 cpu 或 cuda:N")
        with redirect_stdout(sys.stderr):
            import torch
            import funasr
            if device!="cpu":
                if not torch.cuda.is_available():
                    raise RuntimeError("CUDA 不可用，可新建 --device cpu 运行")
                torch.cuda.set_device(device)
            torch.manual_seed(2026)
            self.model = funasr.AutoModel(model=str(folder),device=device,
                disable_update=True,disable_pbar=True,trust_remote_code=False)
        self.key = key
        self.device = device
        self.info = dict(device=device, hardware=torch.cuda.get_device_name(device)
                         if device!="cpu" else "CPU", torch=torch.__version__,
                         funasr=funasr.__version__, engine=type(self.model.model).__name__)

    def infer(self, data, terms):
        import torch
        import numpy as np
        arr = np.frombuffer(decode_wav(data),dtype="<i2").astype("float32") / 32768
        if self.key=="nano":
            input_data = torch.from_numpy(arr)
            options = dict(hotwords=terms, language="中文", itn=False, llm_kwargs={"do_sample":False})
        else:
            input_data = arr
            options = dict(hotword=" ".join(terms) or None)
        if self.device!="cpu":
            torch.cuda.synchronize()
            torch.cuda.reset_peak_memory_stats()
        start = time.perf_counter()
        with torch.inference_mode(), redirect_stdout(sys.stderr):
            result = self.model.generate(input=input_data,cache={},batch_size=1,**options)
        if self.device!="cpu":
            torch.cuda.synchronize()
        if not isinstance(result,list) or len(result)!=1 or not isinstance(result[0].get("text"),str):
            raise ValueError("模型返回格式异常")
        return dict(raw=result[0],seconds=round(time.perf_counter()-start,5),
                    peak_mib=round(torch.cuda.max_memory_allocated()/2**20,2)
                    if self.device!="cpu" else None, environment=self.info)


def release():
    import gc
    gc.collect()
    if "torch" in sys.modules and sys.modules["torch"].cuda.is_available():
        sys.modules["torch"].cuda.empty_cache()
