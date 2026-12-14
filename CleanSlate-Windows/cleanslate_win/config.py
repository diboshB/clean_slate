"""Clean Slate for Windows 11 — Core configuration & history persistence."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


def get_app_data_dir() -> Path:
    base = Path(os.environ.get("APPDATA", str(Path.home() / "AppData" / "Roaming")))
    return base / "CleanSlate"


CONFIG_FILE = get_app_data_dir() / "config.json"
HISTORY_FILE = get_app_data_dir() / "history.json"


@dataclass
class ScanSettings:
    include_app_caches: bool = True
    include_system_logs: bool = True
    include_temp_files: bool = True
    include_old_downloads: bool = False
    old_file_days: int = 90
    large_file_mb: int = 100
    duplicate_min_kb: int = 10
    excluded_paths: list[str] = field(default_factory=list)


@dataclass
class ScheduleSettings:
    enabled: bool = False
    frequency: str = "weekly"  # daily | weekly | monthly
    hour: int = 3
    minute: int = 0


@dataclass
class AppConfig:
    scan: ScanSettings = field(default_factory=ScanSettings)
    schedule: ScheduleSettings = field(default_factory=ScheduleSettings)
    first_run_completed: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "scan": asdict(self.scan),
            "schedule": asdict(self.schedule),
            "first_run_completed": self.first_run_completed,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AppConfig":
        scan_data = data.get("scan", {})
        sched_data = data.get("schedule", {})
        valid_scan = {k: v for k, v in scan_data.items() if k in ScanSettings.__dataclass_fields__}
        valid_sched = {k: v for k, v in sched_data.items() if k in ScheduleSettings.__dataclass_fields__}
        return cls(
            scan=ScanSettings(**valid_scan),
            schedule=ScheduleSettings(**valid_sched),
            first_run_completed=bool(data.get("first_run_completed", False)),
        )


def load_config(path: Path = CONFIG_FILE) -> AppConfig:
    if not path.exists():
        return AppConfig()
    try:
        return AppConfig.from_dict(json.loads(path.read_text(encoding="utf-8")))
    except Exception:
        return AppConfig()


def save_config(cfg: AppConfig, path: Path = CONFIG_FILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cfg.to_dict(), indent=2), encoding="utf-8")


def load_history(path: Path = HISTORY_FILE) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def append_history(entry: dict[str, Any], path: Path = HISTORY_FILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    hist = load_history(path)
    hist.insert(0, entry)
    path.write_text(json.dumps(hist[:100], indent=2), encoding="utf-8")


def format_bytes(num_bytes: int) -> str:
    if num_bytes < 0:
        return "0 B"
    val = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if val < 1024.0 or unit == "TB":
            return f"{int(val)} B" if unit == "B" else f"{val:.2f} {unit}"
        val /= 1024.0
    return f"{num_bytes} B"
