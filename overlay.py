"""浮窗(P4: 历史导航 + 拖动 + 缩放 + 几何持久化)。

P1: 仅显示实时转写。
P2: 加答案面板 + 流式追加。
P3: 不变。
P4: 历史按钮 + 拖动 + 缩放 + 几何持久化 + 状态栏计数。
"""

from __future__ import annotations

import json
from pathlib import Path

from PyQt6.QtCore import QPoint, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QFont, QMouseEvent, QTextCursor
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QSizeGrip,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from config import PROJECT_ROOT

GEOMETRY_FILE = PROJECT_ROOT / ".window_pos.json"


def _load_geometry() -> tuple[QPoint | None, QSize | None]:
    if not GEOMETRY_FILE.exists():
        return None, None
    try:
        data = json.loads(GEOMETRY_FILE.read_text(encoding="utf-8"))
        pos = QPoint(int(data["x"]), int(data["y"])) if "x" in data else None
        size = QSize(int(data["w"]), int(data["h"])) if "w" in data else None
        return pos, size
    except Exception:
        return None, None


def _save_geometry(window: "OverlayWindow") -> None:
    try:
        data = {
            "x": window.x(),
            "y": window.y(),
            "w": window.width(),
            "h": window.height(),
        }
        GEOMETRY_FILE.write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    except Exception:
        pass


class OverlayWindow(QMainWindow):
    # === 跨线程信号 ===
    sig_status = pyqtSignal(str)
    sig_live = pyqtSignal(str)
    sig_question = pyqtSignal(str)
    sig_question_update = pyqtSignal(str)
    sig_answer_start = pyqtSignal()
    sig_chunk = pyqtSignal(str)
    sig_toggle_visibility = pyqtSignal()
    sig_prev = pyqtSignal()
    sig_next = pyqtSignal()
    sig_freeze = pyqtSignal()
    sig_unfreeze = pyqtSignal()

    def __init__(self, overlay_cfg: dict) -> None:
        super().__init__()
        self._cfg = overlay_cfg
        self.setWindowTitle("面试助手")

        flags = (
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setWindowOpacity(float(overlay_cfg.get("opacity", 0.92)))

        width = int(overlay_cfg.get("width", 460))
        height = int(overlay_cfg.get("height", 320))
        self.resize(width, height)

        # 几何还原
        pos, size = _load_geometry()
        if size is not None:
            self.resize(size)
        if pos is not None:
            self.move(pos)

        outer = QWidget(self)
        outer.setObjectName("outer")
        outer.setStyleSheet(
            "QWidget#outer { background: rgba(20, 22, 28, 235);"
            " border-radius: 12px; }"
            "QTextEdit { background: rgba(0,0,0,0); color: #d6dde6;"
            " border: none; padding: 4px; }"
            "QPushButton { background: transparent; color: #9aa0a6;"
            " border: none; font-size: 14px; padding: 2px 8px; }"
            "QPushButton:hover { color: #fdd663; }"
            "QPushButton:disabled { color: #555; }"
        )
        self.setCentralWidget(outer)

        root = QVBoxLayout(outer)
        root.setContentsMargins(14, 10, 14, 10)
        root.setSpacing(6)

        # ===== 顶栏:状态 + 历史 + 关闭 =====
        top = QHBoxLayout()
        top.setSpacing(6)
        self.status_label = QLabel("● 初始化…")
        self.status_label.setStyleSheet("color:#9aa0a6; font-size:12px;")
        top.addWidget(self.status_label, 1)

        self.btn_prev = QPushButton("◀")
        self.btn_prev.setFixedWidth(28)
        self.btn_prev.clicked.connect(self.sig_prev.emit)
        top.addWidget(self.btn_prev)

        self.history_label = QLabel("0/0")
        self.history_label.setStyleSheet("color:#9aa0a6; font-size:12px;")
        self.history_label.setFixedWidth(40)
        self.history_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        top.addWidget(self.history_label)

        self.btn_next = QPushButton("▶")
        self.btn_next.setFixedWidth(28)
        self.btn_next.clicked.connect(self.sig_next.emit)
        top.addWidget(self.btn_next)

        self.btn_close = QPushButton("✕")
        self.btn_close.setFixedWidth(28)
        self.btn_close.clicked.connect(self.close)
        top.addWidget(self.btn_close)
        root.addLayout(top)

        # ===== 问题标签 =====
        font_size = int(overlay_cfg.get("font_size", 15))
        f = QFont("Microsoft YaHei")
        f.setPointSize(font_size)

        self.question_label = QLabel("")
        self.question_label.setWordWrap(True)
        self.question_label.setFont(f)
        self.question_label.setStyleSheet(
            f"color:#fdd663; font-size:{font_size}px; font-weight:600;"
        )
        self.question_label.setMaximumHeight(font_size * 4)
        root.addWidget(self.question_label)

        # ===== 答案面板 =====
        self.answer_view = QTextEdit()
        self.answer_view.setReadOnly(True)
        self.answer_view.setFont(f)
        self.answer_view.setStyleSheet(
            f"color:#d6dde6; font-size:{font_size - 1}px;"
        )
        root.addWidget(self.answer_view, 1)

        # ===== 缩放手柄 =====
        grip = QSizeGrip(self)
        grip.setFixedSize(16, 16)

        # ===== 历史模型 =====
        self._history: list[dict] = []  # [{"question": str, "answer": str}, ...]
        self._nav_idx: int = -1  # -1 表示最新
        self._nav_mode: bool = False  # 浏览历史时为 True,新问题来需切回 False
        self._frozen: bool = False  # 按住冻结键时为 True
        self._drag_pos: QPoint | None = None

        # ===== 信号连接 =====
        self.sig_status.connect(self._on_status)
        self.sig_live.connect(self._on_live)
        self.sig_question.connect(self._on_question)
        self.sig_question_update.connect(self._on_question_update)
        self.sig_answer_start.connect(self._on_answer_start)
        self.sig_chunk.connect(self._on_chunk)

    # ----- 拖动 / 缩放 -----
    def mousePressEvent(self, e: QMouseEvent) -> None:
        if e.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = (
                e.globalPosition().toPoint() - self.frameGeometry().topLeft()
            )

    def mouseMoveEvent(self, e: QMouseEvent) -> None:
        if self._drag_pos is not None and e.buttons() & Qt.MouseButton.LeftButton:
            self.move(e.globalPosition().toPoint() - self._drag_pos)

    def mouseReleaseEvent(self, e: QMouseEvent) -> None:
        self._drag_pos = None
        _save_geometry(self)

    def resizeEvent(self, e) -> None:
        super().resizeEvent(e)
        _save_geometry(self)

    # ----- 历史导航接口(由 main.py 在信号上接线) -----
    def set_frozen(self) -> None:
        """按住冻结键触发,新问题仍记入历史但面板不切。"""
        self._frozen = True

    def clear_frozen(self) -> None:
        """松开冻结键触发,跳到最新并取消冻结。"""
        was_frozen = self._frozen
        self._frozen = False
        if was_frozen:
            self._nav_idx = -1
            self._nav_mode = False
            self._render_history()

    def nav_prev(self) -> None:
        if not self._history:
            return
        if self._nav_idx == -1:
            self._nav_idx = len(self._history) - 1
        elif self._nav_idx > 0:
            self._nav_idx -= 1
        self._nav_mode = True
        self._render_history()

    def nav_next(self) -> None:
        if not self._history:
            return
        if self._nav_idx == -1:
            return
        if self._nav_idx + 1 >= len(self._history):
            self._nav_idx = -1
        else:
            self._nav_idx += 1
        if self._nav_idx == -1:
            self._nav_mode = False
        self._render_history()

    def _render_history(self) -> None:
        if self._nav_idx == -1:
            entry = self._history[-1] if self._history else {"question": "", "answer": ""}
        else:
            entry = self._history[self._nav_idx]
        self.question_label.setText("Q: " + entry.get("question", ""))
        self.answer_view.setPlainText(entry.get("answer", ""))
        self._refresh_history_label()

    def _refresh_history_label(self) -> None:
        total = len(self._history)
        if total == 0:
            cur = 0
        elif self._nav_idx == -1:
            cur = total
        else:
            cur = self._nav_idx + 1
        self.history_label.setText(f"{cur}/{total}")
        self.btn_prev.setEnabled(total > 1)
        self.btn_next.setEnabled(total > 1)

    # ----- 信号 handler -----
    def _on_status(self, text: str) -> None:
        self.status_label.setText(text)

    def _on_live(self, text: str) -> None:
        if text:
            self.question_label.setText("… " + text)
        else:
            self.question_label.setText("")

    def _on_question(self, text: str) -> None:
        # 冻结/浏览期间不切面板,但仍然记入历史
        if self._frozen or self._nav_mode:
            self._history.append({"question": text, "answer": ""})
            self._refresh_history_label()
            return
        # 正常模式:退出浏览、追加历史、切面板
        self._nav_mode = False
        self._nav_idx = -1
        self._history.append({"question": text, "answer": ""})
        self.question_label.setText("Q: " + text)
        self.answer_view.clear()
        self._refresh_history_label()

    def _on_question_update(self, text: str) -> None:
        # turn 合并,只更新最后一条历史
        if self._history:
            self._history[-1]["question"] = text
        if self._frozen or self._nav_mode:
            return
        self.question_label.setText("Q: " + text)
        self.answer_view.clear()

    def _on_answer_start(self) -> None:
        # 浏览/冻结期间不响应面板切换
        if self._nav_mode or self._frozen:
            return
        # 切回最新
        self._nav_idx = -1
        self.answer_view.clear()
        self._refresh_history_label()

    def _on_chunk(self, chunk: str) -> None:
        # 永远把 chunk 追加到历史最后一条(便于冻结后回到历史回看完整答案)
        if self._history:
            self._history[-1]["answer"] += chunk
        if self._nav_mode or self._frozen:
            return
        cursor = self.answer_view.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.insertText(chunk)
        self.answer_view.setTextCursor(cursor)
        sb = self.answer_view.verticalScrollBar()
        sb.setValue(sb.maximum())
