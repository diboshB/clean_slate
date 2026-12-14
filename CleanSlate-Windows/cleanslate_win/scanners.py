"""Windows 11 scanners: Junk (logs/caches only), Privacy, Byte-by-Byte Duplicates, Apps & Startup."""

from __future__ import annotations

import hashlib
import os
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

from .config import ScanSettings, format_bytes

_SENSITIVE_KEYWORDS = (
    "history",
    "cookie",
    "password",
    "login",
    "credential",
    "keychain",
    "auth",
    "token",
    "session",
    "account",
    "web data",
    "autofill",
    "wallet",
)


def is_sensitive_name(name: str) -> bool:
    low = name.lower()
    return any(k in low for k in _SENSITIVE_KEYWORDS)


def get_dir_size(path: Path, excluded: set[str] | None = None) -> tuple[int, int]:
    excluded = excluded or set()
    if str(path) in excluded or path.is_symlink():
        return 0, 0
    if path.is_file():
        try:
            return path.stat().st_size, 1
        except OSError:
            return 0, 0
    total = count = 0
    try:
        with os.scandir(path) as it:
            for entry in it:
                ep = Path(entry.path)
                if str(ep) in excluded or entry.is_symlink():
                    continue
                if entry.is_file(follow_symlinks=False):
                    try:
                        total += entry.stat(follow_symlinks=False).st_size
                        count += 1
                    except OSError:
                        pass
                elif entry.is_dir(follow_symlinks=False):
                    sb, sc = get_dir_size(ep, excluded)
                    total += sb
                    count += sc
    except OSError:
        pass
    return total, count


def _scan_children(base_dir: Path, category: str, excluded: set[str], min_age_days: int = 0) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    if not base_dir.exists() or not base_dir.is_dir():
        return items
    cutoff = time.time() - (min_age_days * 86400) if min_age_days > 0 else None
    try:
        entries = list(os.scandir(base_dir))
    except OSError:
        return items

    for entry in entries:
        p = Path(entry.path)
        if str(p) in excluded or entry.is_symlink() or is_sensitive_name(entry.name):
            continue
        try:
            st = entry.stat(follow_symlinks=False)
        except OSError:
            continue
        if cutoff is not None and st.st_mtime > cutoff:
            continue
        sz, fc = get_dir_size(p, excluded)
        if sz <= 0:
            continue
        items.append({
            "name": entry.name,
            "path": str(p),
            "category": category,
            "size_bytes": sz,
            "size_human": format_bytes(sz),
            "file_count": fc,
        })
    items.sort(key=lambda x: x["size_bytes"], reverse=True)
    return items[:200]


def scan_junk_windows(settings: ScanSettings | None = None, user_profile: Path | None = None) -> dict[str, Any]:
    settings = settings or ScanSettings()
    home = user_profile or Path.home()
    local_app = home / "AppData" / "Local"
    excluded = {str(Path(p)) for p in settings.excluded_paths}
    categories: list[dict[str, Any]] = []

    if settings.include_app_caches:
        cache_items = _scan_children(local_app / "Microsoft" / "Windows" / "Explorer", "Application Caches", excluded)
        cache_items.extend(_scan_children(local_app / "D3DSCache", "Application Caches", excluded))
        categories.append({"id": "app_caches", "name": "Application Caches", "items": cache_items})

    if settings.include_system_logs:
        log_items = _scan_children(local_app / "CrashDumps", "System & App Logs", excluded)
        if user_profile is None:
            log_items.extend(_scan_children(Path("C:/Windows/Logs"), "System & App Logs", excluded))
        categories.append({"id": "system_logs", "name": "System & App Logs", "items": log_items})

    if settings.include_temp_files:
        temp_items = _scan_children(local_app / "Temp", "Temporary Files", excluded)
        if user_profile is None:
            temp_items.extend(_scan_children(Path("C:/Windows/Temp"), "Temporary Files", excluded))
        categories.append({"id": "temp_files", "name": "Temporary Files", "items": temp_items})

    if settings.include_old_downloads:
        dl_items = _scan_children(home / "Downloads", "Old Downloads", excluded, min_age_days=settings.old_file_days)
        categories.append({"id": "old_downloads", "name": f"Old Downloads (>{settings.old_file_days}d)", "items": dl_items})

    for c in categories:
        c["total_bytes"] = sum(i["size_bytes"] for i in c["items"])
        c["total_human"] = format_bytes(c["total_bytes"])
        c["item_count"] = len(c["items"])

    total_b = sum(c["total_bytes"] for c in categories)
    return {
        "categories": categories,
        "total_bytes": total_b,
        "total_human": format_bytes(total_b),
        "total_items": sum(c["item_count"] for c in categories),
    }


def scan_privacy_windows(user_profile: Path | None = None) -> dict[str, Any]:
    home = user_profile or Path.home()
    local_app = home / "AppData" / "Local"
    roaming_app = home / "AppData" / "Roaming"
    items: list[dict[str, Any]] = []

    browsers = [
        ("Google Chrome", local_app / "Google" / "Chrome" / "User Data" / "Default"),
        ("Microsoft Edge", local_app / "Microsoft" / "Edge" / "User Data" / "Default"),
        ("Brave", local_app / "BraveSoftware" / "Brave-Browser" / "User Data" / "Default"),
    ]
    for app_name, prof in browsers:
        if not prof.exists():
            continue
        for rel, kind in [("History", "Browsing History"), ("Network/Cookies", "Cookies"), ("Web Data", "Autofill Data")]:
            p = prof / rel
            if p.exists():
                sz, _ = get_dir_size(p)
                if sz > 0:
                    items.append({"app": app_name, "kind": kind, "path": str(p), "size_bytes": sz, "size_human": format_bytes(sz)})

    recent = roaming_app / "Microsoft" / "Windows" / "Recent"
    if recent.exists():
        sz, _ = get_dir_size(recent)
        if sz > 0:
            items.append({"app": "Windows", "kind": "Recent Items", "path": str(recent), "size_bytes": sz, "size_human": format_bytes(sz)})

    total_b = sum(i["size_bytes"] for i in items)
    return {"items": items, "total_bytes": total_b, "total_human": format_bytes(total_b), "item_count": len(items)}


def _files_identical_byte_by_byte(a: Path, b: Path, chunk_size: int = 65536) -> bool:
    try:
        if a.stat(follow_symlinks=False).st_size != b.stat(follow_symlinks=False).st_size:
            return False
        with a.open("rb") as fa, b.open("rb") as fb:
            while True:
                ba, bb = fa.read(chunk_size), fb.read(chunk_size)
                if ba != bb:
                    return False
                if not ba:
                    return True
    except OSError:
        return False


def find_duplicates(roots: list[Path], min_size_kb: int = 10) -> dict[str, Any]:
    min_bytes = max(1, min_size_kb * 1024)
    by_size: dict[int, list[Path]] = defaultdict(list)
    for root in roots:
        if not root.exists():
            continue
        for dp, dns, fns in os.walk(root, followlinks=False):
            dns[:] = [d for d in dns if d not in {".git", "node_modules", "$Recycle.Bin", "Windows"}]
            for fn in fns:
                fp = Path(dp) / fn
                try:
                    st = fp.stat(follow_symlinks=False)
                    if st.st_size >= min_bytes:
                        by_size[st.st_size].append(fp)
                except OSError:
                    pass

    by_sha: dict[str, list[Path]] = defaultdict(list)
    for sz, paths in by_size.items():
        if len(paths) < 2:
            continue
        for p in paths:
            try:
                h = hashlib.sha256()
                with p.open("rb") as fh:
                    while chunk := fh.read(65536):
                        h.update(chunk)
                by_sha[f"{sz}:{h.hexdigest()}"].append(p)
            except OSError:
                pass

    groups = []
    wasted_total = 0
    for key, paths in by_sha.items():
        clusters: list[list[Path]] = []
        for cand in paths:
            placed = False
            for cl in clusters:
                if _files_identical_byte_by_byte(cl[0], cand):
                    cl.append(cand)
                    placed = True
                    break
            if not placed:
                clusters.append([cand])

        for cl in clusters:
            if len(cl) < 2:
                continue
            entries = sorted(
                [{"path": str(p), "name": p.name, "size_bytes": p.stat().st_size, "size_human": format_bytes(p.stat().st_size), "modified_ts": int(p.stat().st_mtime)} for p in cl],
                key=lambda x: x["modified_ts"],
            )
            for idx, e in enumerate(entries):
                e["is_original"] = idx == 0
            wasted = entries[0]["size_bytes"] * (len(entries) - 1)
            wasted_total += wasted
            groups.append({
                "hash": key.split(":", 1)[1][:12],
                "verified_byte_by_byte": True,
                "wasted_bytes": wasted,
                "wasted_human": format_bytes(wasted),
                "files": entries,
            })

    return {"groups": groups, "group_count": len(groups), "total_wasted_bytes": wasted_total, "total_wasted_human": format_bytes(wasted_total)}


def list_installed_apps_windows() -> list[dict[str, Any]]:
    apps: list[dict[str, Any]] = []
    try:
        import winreg
        roots = [
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
            (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        ]
        seen: set[str] = set()
        for hive, sub in roots:
            try:
                with winreg.OpenKey(hive, sub) as k:
                    for i in range(winreg.QueryInfoKey(k)[0]):
                        sk_name = winreg.EnumKey(k, i)
                        with winreg.OpenKey(k, sk_name) as sk:
                            try:
                                name = winreg.QueryValueEx(sk, "DisplayName")[0]
                                uninst = winreg.QueryValueEx(sk, "UninstallString")[0]
                                if name and name not in seen:
                                    seen.add(name)
                                    apps.append({"name": name, "uninstall_cmd": uninst})
                            except OSError:
                                pass
            except OSError:
                pass
    except ImportError:
        pass
    return sorted(apps, key=lambda a: a["name"].lower())


def list_startup_items_windows() -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    try:
        import winreg
        for scope, hive in [("Current User", winreg.HKEY_CURRENT_USER), ("Local Machine", winreg.HKEY_LOCAL_MACHINE)]:
            try:
                with winreg.OpenKey(hive, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Run") as k:
                    for i in range(winreg.QueryInfoKey(k)[1]):
                        name, val, _ = winreg.EnumValue(k, i)
                        items.append({"name": name, "scope": scope, "command": str(val), "enabled": True})
            except OSError:
                pass
    except ImportError:
        pass
    return items
