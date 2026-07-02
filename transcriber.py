"""faster-whisper 转写器,带静音检测 + partial/final 双回调。

`feed()` 接收音频帧(16 kHz 单声道 float32)。
- 调用方在音频线程/转写线程中持续 push 帧
- 静音达到 silence_duration_sec 后,触发 `on_text` 一次最终结果
- 说话期间每 partial_interval_sec 重跑一次 whisper,触发 `on_partial`
"""

from __future__ import annotations

import threading
import time
from typing import Callable

import numpy as np
from faster_whisper import WhisperModel

TextCallback = Callable[[str], None]


class Transcriber:
    def __init__(
        self,
        asr_cfg: dict,
        audio_cfg: dict,
        on_text: TextCallback,
        on_partial: TextCallback | None = None,
    ) -> None:
        self._silence_threshold = float(audio_cfg["silence_threshold"])
        self._silence_duration = float(audio_cfg["silence_duration_sec"])
        self._min_speech = float(audio_cfg["min_speech_sec"])
        self._max_segment = float(audio_cfg["max_segment_sec"])
        self._partial_interval = float(asr_cfg.get("partial_interval_sec", 1.2))
        self._language = asr_cfg.get("language", "zh")
        self._model_size = asr_cfg.get("model_size", "small")
        self._device = asr_cfg.get("device", "cpu")
        self._compute_type = asr_cfg.get("compute_type", "int8")
        self._cpu_threads = int(asr_cfg.get("cpu_threads", 8))
        self._on_text = on_text
        self._on_partial = on_partial

        self._model = WhisperModel(
            self._model_size,
            device=self._device,
            compute_type=self._compute_type,
            cpu_threads=self._cpu_threads,
        )

        self._buf: list[np.ndarray] = []
        self._buf_lock = threading.Lock()
        self._has_speech = False
        self._silence_run = 0.0
        self._speech_total = 0.0
        self._since_partial = 0.0
        self._last_frame_t = time.monotonic()
        self._frame_step = 0.1  # feed() 调用之间的典型间隔(秒),由调用方传入更准

    def set_frame_step(self, sec: float) -> None:
        """主循环每次 feed 前调用,告知本批音频的时长,用于静音累积。"""
        self._frame_step = float(sec)

    def feed(self, frame: np.ndarray) -> None:
        """喂入一帧 16 kHz 单声道 float32。"""
        if frame.size == 0:
            return

        rms = float(np.sqrt(np.mean(np.square(frame)) + 1e-12))
        step = self._frame_step if self._frame_step > 0 else 0.1

        with self._buf_lock:
            if rms >= self._silence_threshold:
                if not self._has_speech:
                    self._has_speech = True
                self._buf.append(frame.copy())
                self._speech_total += step
                self._silence_run = 0.0
                self._since_partial += step

                total = self._total_seconds()
                if (
                    self._on_partial is not None
                    and self._since_partial >= self._partial_interval
                    and total >= self._min_speech
                ):
                    self._since_partial = 0.0
                    audio = self._concat()
                    if audio.size > 0:
                        text = self._transcribe(audio, partial=True)
                        if text:
                            self._on_partial(text)

                if total >= self._max_segment:
                    self._flush_locked()
            else:
                # 静音帧只用于推进计时,不写入 buffer
                self._silence_run += step
                if self._has_speech and self._silence_run >= self._silence_duration:
                    self._flush_locked()
                elif not self._has_speech and self._speech_total + self._silence_run > self._max_segment * 2:
                    # 长时间无语音,清空累积避免漂移
                    self._buf.clear()
                    self._speech_total = 0.0
                    self._silence_run = 0.0

    def flush(self) -> None:
        """强制结束当前段(用于停止)。"""
        with self._buf_lock:
            if self._has_speech and self._buf:
                self._flush_locked()

    def _flush_locked(self) -> None:
        audio = self._concat()
        self._buf.clear()
        self._has_speech = False
        self._silence_run = 0.0
        self._speech_total = 0.0
        self._since_partial = 0.0
        if audio.size == 0 or len(audio) / self._target_rate() < self._min_speech:
            return
        text = self._transcribe(audio, partial=False)
        if text:
            self._on_text(text)

    def _target_rate(self) -> float:
        return 16000.0  # capture 强制重采样到 16 kHz

    def _total_seconds(self) -> float:
        return sum(b.shape[0] for b in self._buf) / self._target_rate()

    def _concat(self) -> np.ndarray:
        if not self._buf:
            return np.zeros(0, dtype=np.float32)
        return np.concatenate(self._buf).astype(np.float32)

    def _transcribe(self, audio: np.ndarray, partial: bool) -> str:
        try:
            segments, _ = self._model.transcribe(
                audio,
                language=self._language,
                beam_size=1,
                vad_filter=not partial,
                without_timestamps=True,
                initial_prompt="以下是简体中文普通话的内容。" if self._language == "zh" else None,
            )
            text = "".join(seg.text for seg in segments).strip()
            return text
        except Exception:
            return ""
