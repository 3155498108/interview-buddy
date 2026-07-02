"""入口。

- 单实例锁(TCP 49231)
- 装配 Pipeline + Overlay
- 启动全局快捷键
- 启动 Qt 事件循环
"""

from __future__ import annotations

import logging
import socket
import sys
from contextlib import contextmanager
from typing import Iterator

from PyQt6.QtWidgets import QApplication

from config import load_config
from context_loader import build_context
from hotkeys import HotkeyManager
from overlay import OverlayWindow
from pipeline import Pipeline

logger = logging.getLogger("interview_buddy")

SINGLE_INSTANCE_PORT = 49231


@contextmanager
def _single_instance() -> Iterator[socket.socket | None]:
    """获取单实例锁。yield 出锁住的 socket(供主进程持有,关闭时自动释放)。
    若无法获取(端口已占用),yield None,主进程应当退出。
    """
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        sock.bind(("127.0.0.1", SINGLE_INSTANCE_PORT))
        sock.listen(1)
        yield sock
    except OSError:
        sock.close()
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s2:
                s2.connect(("127.0.0.1", SINGLE_INSTANCE_PORT))
                s2.sendall(b"show")
        except Exception:
            pass
        logger.info("已有运行中的实例,本次启动已退出。")
        yield None


def _toggle_overlay(overlay: OverlayWindow) -> None:
    if overlay.isVisible():
        overlay.hide()
    else:
        overlay.show()
        overlay.activateWindow()
        overlay.raise_()


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    cfg = load_config()

    with _single_instance() as lock:
        if lock is None:
            return 0

        app = QApplication(sys.argv)
        app.setQuitOnLastWindowClosed(False)

        overlay = OverlayWindow(cfg["overlay"])
        overlay.show()

        pipeline = Pipeline(cfg, overlay)
        pipeline.set_context(build_context(cfg))
        pipeline.start()

        # 关闭按钮:直接退出 Qt 循环(也会触发 pipeline.stop)
        overlay.btn_close.clicked.disconnect()
        overlay.btn_close.clicked.connect(app.quit)
        app.aboutToQuit.connect(pipeline.stop)

        # 历史导航(信号自发自收)
        overlay.sig_prev.connect(overlay.nav_prev)
        overlay.sig_next.connect(overlay.nav_next)
        overlay.sig_toggle_visibility.connect(lambda: _toggle_overlay(overlay))

        # 冻结/解冻:按住 F8 期间,新问题进历史但答案面板定格
        overlay.sig_freeze.connect(overlay.set_frozen)
        overlay.sig_unfreeze.connect(overlay.clear_frozen)

        # ===== 全局快捷键 =====
        hk_cfg = cfg.get("hotkeys", {})
        bindings: dict[str, object] = {
            hk_cfg.get("toggle_overlay", "ctrl+alt+h"): overlay.sig_toggle_visibility.emit,
            hk_cfg.get("prev_answer", "ctrl+alt+left"): overlay.sig_prev.emit,
            hk_cfg.get("next_answer", "ctrl+alt+right"): overlay.sig_next.emit,
        }
        hkm = HotkeyManager(bindings)  # type: ignore[arg-type]
        hk_ok = hkm.start()
        hkm.add_hold(
            hk_cfg.get("freeze_hold", "f8"),
            overlay.sig_freeze.emit,
            overlay.sig_unfreeze.emit,
        )

        if not hk_ok:
            overlay.sig_status.emit(pipeline.status_info + " | 全局快捷键不可用")
            logger.warning("全局快捷键注册失败,可用浮窗按钮代替")

        return app.exec()


if __name__ == "__main__":
    sys.exit(main())
