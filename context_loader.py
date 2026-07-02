"""上下文加载器。

从 `cfg["context_files"]` 读取简历 / JD 等材料,拼成大字符串。
- .md / .txt / .markdown → 直接读 utf-8
- .pdf → pdfplumber(对中文支持最稳的库)
- 缺失 / 不支持的扩展名 → 静默跳过

每个 PDF 上限 50 页、200 KB,过长截断并标注。
"""

from __future__ import annotations

from pathlib import Path

from config import PROJECT_ROOT

PDF_MAX_PAGES = 50
PDF_MAX_BYTES = 200_000


def _read_text(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in {".txt", ".md", ".markdown", ""}:
        return path.read_text(encoding="utf-8", errors="ignore")

    if suffix == ".pdf":
        try:
            import pdfplumber  # type: ignore[import-untyped]
        except ImportError:
            return "[缺少 pdfplumber,无法读取 PDF]"

        try:
            chunks: list[str] = []
            with pdfplumber.open(str(path)) as pdf:
                for i, page in enumerate(pdf.pages):
                    if i >= PDF_MAX_PAGES:
                        chunks.append("[...内容已截断:超过页数上限...]")
                        break
                    try:
                        text = page.extract_text() or ""
                    except Exception:
                        text = ""
                    if text:
                        chunks.append(text)
                    # 字节预算
                    total = sum(len(c.encode("utf-8")) for c in chunks)
                    if total > PDF_MAX_BYTES:
                        chunks.append("[...内容已截断:超过字节上限...]")
                        break
            return "\n".join(chunks)
        except Exception as e:
            return f"[读取 PDF 失败:{e}]"

    return ""


def build_context(cfg: dict) -> str:
    """读取 cfg["context"] 内联 + cfg["context_files"] 文件,拼成一份上下文。"""
    parts: list[str] = []

    inline = (cfg.get("context") or "").strip()
    if inline:
        parts.append(inline)

    for raw in cfg.get("context_files") or []:
        if not isinstance(raw, str):
            continue
        p = Path(raw)
        if not p.is_absolute():
            p = PROJECT_ROOT / raw
        if not p.exists():
            continue
        if p.suffix.lower() not in {".txt", ".md", ".markdown", ".pdf"}:
            continue
        try:
            content = _read_text(p).strip()
        except Exception:
            continue
        if content:
            parts.append(content)

    return "\n\n".join(parts)
