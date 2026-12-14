"""Clean Slate for Windows 11 — Desktop GUI (auto-syncs Windows 11 Light/Dark theme)."""

from __future__ import annotations

import shutil
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from .cleaner import apply_windows_schedule, move_to_recycle_bin
from .config import format_bytes, load_config, load_history, save_config
from .scanners import (
    find_duplicates,
    list_installed_apps_windows,
    list_startup_items_windows,
    scan_junk_windows,
    scan_privacy_windows,
)


def detect_windows_theme() -> str:
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            val, _ = winreg.QueryValueEx(k, "AppsUseLightTheme")
            return "Light" if int(val) == 1 else "Dark"
    except Exception:
        return "Dark"


class CleanSlateWindowsGUI(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Clean Slate — Windows 11 Optimizer")
        self.geometry("1120x640")
        self.minsize(980, 580)
        self.cfg = load_config()
        mode = detect_windows_theme()
        bg = "#202020" if mode == "Dark" else "#f3f3f3"
        fg = "#ffffff" if mode == "Dark" else "#1a1a1a"
        self.configure(bg=bg)

        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=16, pady=16)

        # Overview
        ov = tk.Frame(nb, bg=bg, padx=16, pady=16)
        nb.add(ov, text="Overview")
        usage = shutil.disk_usage("C:/" if Path("C:/").exists() else "/")
        tk.Label(ov, text="System Overview", bg=bg, fg=fg, font=("Segoe UI", 18, "bold")).pack(anchor="w")
        tk.Label(
            ov,
            text=f"Drive Free: {format_bytes(usage.free)} of {format_bytes(usage.total)}",
            bg=bg,
            fg=fg,
            font=("Segoe UI", 12),
        ).pack(anchor="w", pady=8)
        tk.Button(ov, text="Run Smart Scan", command=self._smart_scan).pack(anchor="w", pady=6)

        # Junk
        jk = tk.Frame(nb, bg=bg, padx=16, pady=16)
        nb.add(jk, text="Junk Cleaner")
        self.junk_list = tk.Listbox(jk, selectmode="extended")
        self.junk_list.pack(fill="both", expand=True)
        tk.Button(jk, text="Scan Junk", command=self._scan_junk).pack(side="left", pady=8)
        tk.Button(jk, text="Move to Recycle Bin", command=self._clean_junk).pack(side="left", padx=8, pady=8)

        # Duplicates
        dp = tk.Frame(nb, bg=bg, padx=16, pady=16)
        nb.add(dp, text="Duplicates (Byte-by-Byte)")
        self.dup_list = tk.Listbox(dp, selectmode="extended")
        self.dup_list.pack(fill="both", expand=True)
        tk.Button(dp, text="Scan Downloads for Duplicates", command=self._scan_dups).pack(side="left", pady=8)
        tk.Button(dp, text="Move Selected to Recycle Bin", command=self._clean_dups).pack(side="left", padx=8, pady=8)

        # Apps & Startup
        ap = tk.Frame(nb, bg=bg, padx=16, pady=16)
        nb.add(ap, text="Apps & Startup")
        self.app_list = tk.Listbox(ap)
        self.app_list.pack(fill="both", expand=True)
        tk.Button(ap, text="Load Installed Apps & Startup", command=self._load_apps).pack(anchor="w", pady=8)

    def _smart_scan(self) -> None:
        res = scan_junk_windows(self.cfg.scan)
        messagebox.showinfo("Smart Scan", f"Found {res['total_human']} of safe-to-clean logs and caches ({res['total_items']} items).")

    def _scan_junk(self) -> None:
        self.junk_list.delete(0, "end")
        self._junk_paths = []
        for cat in scan_junk_windows(self.cfg.scan)["categories"]:
            for item in cat["items"]:
                self.junk_list.insert("end", f"[{cat['name']}] {item['size_human']} — {item['path']}")
                self._junk_paths.append(item["path"])

    def _clean_junk(self) -> None:
        paths = [self._junk_paths[i] for i in self.junk_list.curselection()]
        if paths and messagebox.askyesno("Confirm", f"Move {len(paths)} item(s) to Recycle Bin?"):
            res = move_to_recycle_bin(paths, "Junk Cleaner")
            self.junk_list.delete(0, "end")
            messagebox.showinfo("Done", f"Moved {res['deleted_count']} item(s) ({res['freed_human']}).")

    def _scan_dups(self) -> None:
        self.dup_list.delete(0, "end")
        self._dup_paths = []
        res = find_duplicates([Path.home() / "Downloads"])
        for g in res["groups"]:
            for f in g["files"]:
                tag = "ORIGINAL" if f["is_original"] else "DUPLICATE"
                self.dup_list.insert("end", f"[{tag}] {f['size_human']} — {f['path']}")
                self._dup_paths.append(f["path"])

    def _clean_dups(self) -> None:
        paths = [self._dup_paths[i] for i in self.dup_list.curselection()]
        if paths and messagebox.askyesno("Confirm", f"Move {len(paths)} duplicate(s) to Recycle Bin?"):
            move_to_recycle_bin(paths, "Duplicates")
            self.dup_list.delete(0, "end")

    def _load_apps(self) -> None:
        self.app_list.delete(0, "end")
        for app in list_installed_apps_windows():
            self.app_list.insert("end", f"[APP] {app['name']}")
        for st in list_startup_items_windows():
            self.app_list.insert("end", f"[STARTUP] {st['name']} — {st['command']}")


if __name__ == "__main__":
    CleanSlateWindowsGUI().mainloop()
