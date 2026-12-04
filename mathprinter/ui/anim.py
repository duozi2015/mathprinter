"""基于 after() 的轻量补间动画。"""

from __future__ import annotations

import os
import time
from typing import Callable

Easing = Callable[[float], float]

REDUCED_MOTION = os.environ.get("MATHPINTER_REDUCED_MOTION", "") in {"1", "true", "yes"}


def ease_out_cubic(t: float) -> float:
    return 1.0 - (1.0 - t) ** 3


def ease_in_out_cubic(t: float) -> float:
    if t < 0.5:
        return 4.0 * t * t * t
    return 1.0 - (-2.0 * t + 2.0) ** 3 / 2.0


class Animator:
    """一个控件上的动画调度器；同一个 key 会自动取消旧动画。"""

    def __init__(self, widget) -> None:
        self.widget = widget
        self._jobs: dict[str, str] = {}

    def tween(
        self,
        key: str,
        duration: float,
        on_frame: Callable[[float], None],
        *,
        easing: Easing = ease_out_cubic,
        on_done: Callable[[], None] | None = None,
    ) -> None:
        self.cancel(key)

        if REDUCED_MOTION or duration <= 0:
            on_frame(1.0)
            if on_done:
                on_done()
            return

        start = time.perf_counter()

        def step() -> None:
            try:
                if not self.widget.winfo_exists():
                    return
            except Exception:  # noqa: BLE001 - 控件可能已被销毁
                return

            elapsed = (time.perf_counter() - start) / duration
            t = min(1.0, max(0.0, elapsed))
            on_frame(easing(t))
            if t < 1.0:
                self._jobs[key] = self.widget.after(16, step)
            else:
                self._jobs.pop(key, None)
                if on_done:
                    on_done()

        self._jobs[key] = self.widget.after(0, step)

    def cancel(self, key: str) -> None:
        job = self._jobs.pop(key, None)
        if job:
            try:
                self.widget.after_cancel(job)
            except Exception:  # noqa: BLE001
                pass

    def cancel_all(self) -> None:
        for key in list(self._jobs):
            self.cancel(key)
