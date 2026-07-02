"""配置加载。

读取 config.json(缺省回退到 config.example.json)。
环境变量 LLM_API_KEY 优先于 config.json 中的 llm.api_key。
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent


def _deep_merge(base: dict[str, Any], overlay: dict[str, Any]) -> dict[str, Any]:
    """递归合并 overlay 到 base,overlay 字段优先。"""
    out = dict(base)
    for k, v in overlay.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def load_config() -> dict[str, Any]:
    """加载配置,应用环境变量覆盖。"""
    cfg_path = PROJECT_ROOT / "config.json"
    example_path = PROJECT_ROOT / "config.example.json"

    cfg: dict[str, Any] = {}
    if cfg_path.exists():
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        cfg["_config_path"] = str(cfg_path)
    elif example_path.exists():
        cfg = json.loads(example_path.read_text(encoding="utf-8"))
        cfg["_config_path"] = str(example_path)
    else:
        raise FileNotFoundError(
            "未找到 config.json 或 config.example.json,请先创建。"
        )

    # 环境变量覆盖
    env_key = os.environ.get("LLM_API_KEY")
    if env_key:
        cfg.setdefault("llm", {})["api_key"] = env_key

    # 默认值填充(防止 config.json 缺字段)
    cfg.setdefault("llm", {})
    cfg["llm"].setdefault("provider", "MiniMax")
    cfg["llm"].setdefault("base_url", "https://api.MiniMax.com/v1")
    cfg["llm"].setdefault("model", "MiniMax-M3")
    cfg["llm"].setdefault("extra_body", {})
    cfg["llm"].setdefault(
        "system_prompt",
        "你是求职者的实时面试辅助。第一人称、口语、简短回答。",
    )
    cfg["llm"].setdefault("fast_context", "")

    cfg.setdefault("asr", {})
    for k, v in {
        "model_size": "small",
        "device": "cpu",
        "compute_type": "int8",
        "language": "zh",
        "cpu_threads": 8,
        "partial_interval_sec": 1.2,
    }.items():
        cfg["asr"].setdefault(k, v)

    cfg.setdefault("audio", {})
    for k, v in {
        "sample_rate": 16000,
        "silence_threshold": 0.012,
        "silence_duration_sec": 0.6,
        "min_speech_sec": 0.6,
        "max_segment_sec": 15.0,
    }.items():
        cfg["audio"].setdefault(k, v)

    cfg.setdefault("detector", {})
    cfg["detector"].setdefault("merge_window_sec", 4.0)

    cfg.setdefault("context", "")
    cfg.setdefault("context_files", [])

    cfg.setdefault("hotkeys", {})
    for k, v in {
        "toggle_overlay": "ctrl+alt+h",
        "prev_answer": "ctrl+alt+left",
        "next_answer": "ctrl+alt+right",
        "freeze_hold": "f8",
    }.items():
        cfg["hotkeys"].setdefault(k, v)

    cfg.setdefault("overlay", {})
    for k, v in {
        "opacity": 0.92,
        "width": 460,
        "height": 320,
        "font_size": 15,
    }.items():
        cfg["overlay"].setdefault(k, v)

    return cfg
