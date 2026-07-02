"""总编排。

音频帧 → 转写 → LLM 流式输出。
- turn 合并:同一句的多次 final 在 merge_window_sec 内拼成同一条
- 过期取消:`self._gen` 自增,LLM worker 每次 yield 前检查 `gen != self._gen`
  则静默退出,保证用户永远只看到最新问题的答案
"""

from __future__ import annotations

import queue
import threading
import time

import numpy as np

from audio_capture import AudioCapture
from llm import LLMClient
from transcriber import Transcriber


class Pipeline:
    """连接 AudioCapture → Transcriber → LLM → overlay 信号的编排。"""

    def __init__(self, cfg: dict, overlay) -> None:
        self._cfg = cfg
        self._overlay = overlay
        self._audio: AudioCapture | None = None
        self._transcriber: Transcriber | None = None
        self._llm: LLMClient | None = None
        self._audio_queue: queue.Queue[np.ndarray] = queue.Queue(maxsize=200)
        self._pump_thread: threading.Thread | None = None

        # turn 合并状态
        self._buf_text: str = ""
        self._buf_t: float = 0.0
        self._merge_window: float = float(cfg.get("detector", {}).get("merge_window_sec", 4.0))

        # LLM 取消
        self._gen: int = 0
        self._gen_lock = threading.Lock()

        # 上下文 / system prompt 由 P3 注入
        self._context: str = ""
        self._system_prompt: str = cfg.get("llm", {}).get(
            "system_prompt", "你是求职者的实时面试辅助,简短回答。"
        )

    def set_context(self, context: str, system_prompt: str | None = None) -> None:
        """由 main.py 在启动时注入上下文(P3)。"""
        self._context = context
        if system_prompt is not None:
            self._system_prompt = system_prompt

    @property
    def status_info(self) -> str:
        """供状态栏展示用。安全访问私有字段。"""
        device = self._audio.device_name if self._audio else "?"
        model = self._llm.model_name if self._llm else "?"
        ready = self._audio is not None and getattr(self._audio, "_running", False)
        return f"● {'监听中' if ready else '待机'}:{device} | 模型:{model}"

    def start(self) -> None:
        audio_cfg = self._cfg["audio"]
        asr_cfg = self._cfg["asr"]
        llm_cfg = self._cfg.get("llm", {})

        self._transcriber = Transcriber(
            asr_cfg=asr_cfg,
            audio_cfg=audio_cfg,
            on_text=self._on_final,
            on_partial=self._on_partial,
        )

        self._audio = AudioCapture(
            target_rate=int(audio_cfg["sample_rate"]),
            on_frame=self._on_frame,
        )
        try:
            self._audio.start()
        except Exception as e:
            self._overlay.sig_status.emit(f"● 音频启动失败: {e}")
            return

        self._overlay.sig_status.emit(f"● 监听中:{self._audio.device_name}")

        # 初始化 LLM(失败也不致命,只需 disable LLM 路径)
        llm_init_ok = True
        try:
            self._llm = LLMClient(llm_cfg)
        except Exception as e:
            llm_init_ok = False
            self._overlay.sig_status.emit(f"● LLM 未就绪: {e}")
        if llm_init_ok:
            self._overlay.sig_status.emit(
                f"● 监听中:{self._audio.device_name} | 模型:{self._llm.model_name}"
            )
            # 预热 HTTPS/TLS 连接
            threading.Thread(target=self._warmup, daemon=True).start()

        self._pump_thread = threading.Thread(target=self._pump, daemon=True)
        self._pump_thread.start()

    def _warmup(self) -> None:
        if self._llm is None:
            return
        try:
            list(self._llm.stream_answer("你好", self._context, self._system_prompt))
        except Exception:
            pass  # 预热失败不致命

    def stop(self) -> None:
        if self._audio is not None:
            self._audio.stop()
        if self._transcriber is not None:
            self._transcriber.flush()
        # 让抽水线程自然退出
        self._audio_queue.put_nowait(np.zeros(0, dtype=np.float32))

    def _on_frame(self, frame: np.ndarray) -> None:
        try:
            self._audio_queue.put_nowait(frame)
        except queue.Full:
            pass

    def _pump(self) -> None:
        assert self._transcriber is not None
        target_rate = 16000
        while True:
            try:
                frame = self._audio_queue.get(timeout=0.5)
            except queue.Empty:
                continue
            if frame.size == 0:
                break
            self._transcriber.set_frame_step(len(frame) / target_rate)
            self._transcriber.feed(frame)

    def _on_partial(self, text: str) -> None:
        if text:
            self._overlay.sig_live.emit(text)

    def _on_final(self, text: str) -> None:
        if not text:
            return

        now = time.monotonic()
        is_new_turn = (
            not self._buf_text or (now - self._buf_t) > self._merge_window
        )

        if is_new_turn:
            self._buf_text = text
            self._buf_t = now
            self._overlay.sig_live.emit("")
            self._overlay.sig_question.emit(text)
        else:
            self._buf_text = (self._buf_text + text).strip()
            self._buf_t = now
            self._overlay.sig_live.emit("")
            self._overlay.sig_question_update.emit(self._buf_text)

        if self._llm is None:
            return

        # 自增代际,触发取消
        with self._gen_lock:
            self._gen += 1
            gen = self._gen

        question = self._buf_text
        threading.Thread(
            target=self._run_llm, args=(gen, question), daemon=True
        ).start()

    def _run_llm(self, gen: int, question: str) -> None:
        if self._llm is None:
            return
        self._overlay.sig_answer_start.emit()
        try:
            for chunk in self._llm.stream_answer(
                question, self._context, self._system_prompt
            ):
                with self._gen_lock:
                    if gen != self._gen:
                        return
                self._overlay.sig_chunk.emit(chunk)
        except Exception:
            return
