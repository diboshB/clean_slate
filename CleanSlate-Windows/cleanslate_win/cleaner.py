"""Windows 11 Recycle Bin cleaner and Windows Task Scheduler (schtasks) integration."""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from .config import ScheduleSettings, append_history, format_bytes
from .scanners import get_dir_size


def move_to_recycle_bin(paths: list[str], category: str = "Manual Clean", record_history: bool = True) -> dict[str, Any]:
    deleted = []
    failed = []
    freed = 0

    for raw in paths:
        p = Path(raw)
        if not p.exists():
            failed.append({"path": str(p), "error": "Not found"})
            continue
        sz, _ = get_dir_size(p)
        try:
            escaped = str(p).replace("'", "''")
            ps = (
                "Add-Type -AssemblyName Microsoft.VisualBasic; "
                f"if (Test-Path -LiteralPath '{escaped}' -PathType Container) {{ "
                f"[Microsoft.VisualBasic.FileIO.FileSystem]::DeleteDirectory('{escaped}','OnlyErrorDialogs','SendToRecycleBin') "
                "} else { "
                f"[Microsoft.VisualBasic.FileIO.FileSystem]::DeleteFile('{escaped}','OnlyErrorDialogs','SendToRecycleBin') }}"
            )
            res = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=15)
            if res.returncode != 0:
                raise RuntimeError(res.stderr.strip() or "PowerShell Recycle Bin move failed")
            freed += sz
            deleted.append({"path": str(p), "size_bytes": sz})
        except Exception as exc:
            failed.append({"path": str(p), "error": str(exc)})

    result = {
        "deleted_count": len(deleted),
        "failed_count": len(failed),
        "freed_bytes": freed,
        "freed_human": format_bytes(freed),
        "deleted": deleted,
        "failed": failed,
    }
    if record_history and deleted:
        append_history({
            "timestamp": int(time.time()),
            "category": category,
            "deleted_count": len(deleted),
            "freed_bytes": freed,
            "freed_human": result["freed_human"],
        })
    return result


def apply_windows_schedule(schedule: ScheduleSettings) -> dict[str, Any]:
    task_name = "CleanSlateAutoClean"
    if not schedule.enabled:
        subprocess.run(["schtasks", "/Delete", "/TN", task_name, "/F"], capture_output=True)
        return {"enabled": False}

    freq_map = {"daily": "DAILY", "weekly": "WEEKLY", "monthly": "MONTHLY"}
    sc = freq_map.get(schedule.frequency, "WEEKLY")
    start_time = f"{schedule.hour:02d}:{schedule.minute:02d}"
    cmd = f'"{sys.executable}" -m cleanslate_win --auto-clean'
    res = subprocess.run(
        ["schtasks", "/Create", "/TN", task_name, "/TR", cmd, "/SC", sc, "/ST", start_time, "/F"],
        capture_output=True,
        text=True,
    )
    return {"enabled": res.returncode == 0, "stderr": res.stderr.strip()}
