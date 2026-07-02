"""系统音频捕获(WASAPI loopback)。

仅 Windows。使用 PyAudioWPatch 监听默认扬声器的回环流。
读取 int16 PCM,转单声道 float32,线性插值重采样到目标采样率。
"""

from __future__ import annotations

import threading
from typing import Callable

import numpy as np

try:
    import pyaudiowpatch as pyaudio
    _PA_TYPE_WASAPI = pyaudio.paWASAPI
except ImportError:
    import pyaudio  # type: ignore[no-redef]
    _PA_TYPE_WASAPI = pyaudio.paWASAPI


FrameCallback = Callable[[np.ndarray], None]


def _pick_loopback_device(pa: pyaudio.PyAudio) -> tuple[int, str]:
    """选择默认扬声器的同名 loopback 设备,失败则找任意 loopback。"""
    try:
        wasapi_info = pa.get_host_api_info_by_type(_PA_TYPE_WASAPI)
        default_output_idx = wasapi_info.get("defaultOutputDevice")
        if default_output_idx is not None and default_output_idx >= 0:
            default_out = pa.get_device_info_by_index(default_output_idx)
            default_name = default_out.get("name", "")
            for i in range(pa.get_device_count()):
                info = pa.get_device_info_by_index(i)
                if info.get("isLoopbackDevice") and default_name and default_name in info.get("name", ""):
                    return i, info.get("name", "")
    except Exception:
        pass

    # 回退:任意 loopback
    for i in range(pa.get_device_count()):
        info = pa.get_device_info_by_index(i)
        if info.get("isLoopbackDevice"):
            return i, info.get("name", "")

    raise RuntimeError(
        "找不到 WASAPI loopback 设备。请确认 Windows 10/11 且音频服务正常。"
    )


class AudioCapture:
    """在后台线程中拉取系统音频帧,推给 on_frame 回调。"""

    def __init__(
        self,
        target_rate: int = 16000,
        frame_ms: int = 100,
        on_frame: FrameCallback | None = None,
    ) -> None:
        self._target_rate = target_rate
        self._frame_ms = frame_ms
        self._on_frame = on_frame
        self._running = False
        self._thread: threading.Thread | None = None
        self._pa: pyaudio.PyAudio | None = None
        self._stream: pyaudio.Stream | None = None
        self._device_index: int | None = None
        self._device_name: str = ""

    @property
    def device_name(self) -> str:
        return self._device_name

    def start(self) -> None:
        if self._running:
            return
        self._pa = pyaudio.PyAudio()
        self._device_index, self._device_name = _pick_loopback_device(self._pa)
        info = self._pa.get_device_info_by_index(self._device_index)
        native_rate = int(info.get("defaultSampleRate", 48000))
        max_in = int(info.get("maxInputChannels", 2))

        frames_per_buffer = max(1, int(native_rate * self._frame_ms / 1000))

        self._stream = self._pa.open(
            format=pyaudio.paInt16,
            channels=max_in,
            rate=native_rate,
            input=True,
            input_device_index=self._device_index,
            frames_per_buffer=frames_per_buffer,
        )

        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _loop(self) -> None:
        assert self._stream is not None
        native_rate = int(self._stream._rate)  # type: ignore[attr-defined]
        channels = int(self._stream._channels)  # type: ignore[attr-defined]

        while self._running:
            try:
                data = self._stream.read(512, exception_on_overflow=False)
            except Exception:
                continue
            if not data:
                continue

            arr = np.frombuffer(data, dtype=np.int16).astype(np.float32) / 32768.0
            if arr.size == 0:
                continue
            if channels > 1:
                arr = arr.reshape(-1, channels).mean(axis=1)

            if native_rate != self._target_rate and len(arr) > 1:
                x_old = np.linspace(0, 1, num=len(arr))
                x_new = np.linspace(0, 1, num=int(len(arr) * self._target_rate / native_rate))
                arr = np.interp(x_new, x_old, arr).astype(np.float32)

            if self._on_frame is not None:
                self._on_frame(arr)

    def stop(self) -> None:
        self._running = False
        if self._thread is not None:
            self._thread.join(timeout=2.0)
        if self._stream is not None:
            try:
                self._stream.stop_stream()
                self._stream.close()
            except Exception:
                pass
            self._stream = None
        if self._pa is not None:
            try:
                self._pa.terminate()
            except Exception:
                pass
            self._pa = None
