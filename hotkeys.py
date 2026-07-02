"""全局快捷键。

基于 `keyboard` 库,在后台线程触发回调。
`overlay.sig_*.emit()` 是 PyQt 信号,跨线程安全(queued connection)。
如果 `keyboard` 不可用(权限不足 / 反作弊拦截),安静地整体失效。
"""

from __future__ import annotations

from typing import Callable


class HotkeyManager:
    def __init__(self, bindings: dict[str, Callable[[], None]]) -> None:
        self._bindings = bindings
        self._registered: list[str] = []
        self._hold_handles: list = []
        self._available: bool = False

    def start(self) -> bool:
        try:
            import keyboard  # type: ignore[import-untyped]
        except Exception:
            return False

        try:
            for trigger, cb in self._bindings.items():
                if trigger.startswith("hold:"):
                    continue
                keyboard.add_hotkey(trigger, cb, suppress=False)
                self._registered.append(trigger)
            self._available = True
            return True
        except Exception:
            return False

    def add_hold(
        self,
        key: str,
        on_press: Callable[[], None],
        on_release: Callable[[], None],
    ) -> bool:
        try:
            import keyboard  # type: ignore[import-untyped]
        except Exception:
            return False
        try:
            keyboard.on_press_key(key, lambda _: on_press(), suppress=False)
            keyboard.on_release_key(
                key, lambda _: on_release(), suppress=False
            )
            return True
        except Exception:
            return False

    def stop(self) -> None:
        try:
            import keyboard  # type: ignore[import-untyped]
            keyboard.unhook_all()
        except Exception:
            pass
