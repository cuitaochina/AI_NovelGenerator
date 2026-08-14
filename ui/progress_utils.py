# ui/progress_utils.py
# -*- coding: utf-8 -*-

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional


@dataclass
class GenerationProgressState:
    running: bool = False
    phase: str = "空闲"
    value: float = 0.0
    cancellable: bool = False
    cancel_requested: bool = False


class GenerationCancelToken:
    def __init__(self) -> None:
        self._cancel_requested = False

    def request_cancel(self) -> None:
        self._cancel_requested = True

    def is_cancelled(self) -> bool:
        return self._cancel_requested


ProgressCallback = Callable[[str, Optional[float]], None]
