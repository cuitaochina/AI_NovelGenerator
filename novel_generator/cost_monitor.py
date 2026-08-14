# novel_generator/cost_monitor.py
# -*- coding: utf-8 -*-

from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path
import json
import threading
from typing import Any


@dataclass
class CostSnapshot:
    project_path: str
    chapter_num: int
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    estimated_cost_usd: float = 0.0
    model_name: str = ""


class CostMonitor:
    def __init__(self, project_path: str) -> None:
        self.project_path = Path(project_path)
        self.report_path = self.project_path / "cost_reports" / "cost_summary.json"
        self.report_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def record(self, snapshot: CostSnapshot) -> None:
        with self._lock:
            data: dict[str, Any] = {}
            if self.report_path.exists():
                try:
                    data = json.loads(self.report_path.read_text(encoding="utf-8"))
                except Exception:
                    data = {}
            chapters = data.setdefault("chapters", [])
            chapters.append(asdict(snapshot))
            totals = data.setdefault("totals", {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "estimated_cost_usd": 0.0})
            totals["prompt_tokens"] += snapshot.prompt_tokens
            totals["completion_tokens"] += snapshot.completion_tokens
            totals["total_tokens"] += snapshot.total_tokens
            totals["estimated_cost_usd"] += snapshot.estimated_cost_usd
            self.report_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
