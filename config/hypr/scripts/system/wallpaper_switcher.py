#!/usr/bin/env python3
# wallpaper_switcher.py — Wallpaper switcher tool.

import os
import re
import sys
import glob
import subprocess
import time
import shutil
from pathlib import Path

SCRIPT_DIR = os.path.dirname(os.path.realpath(__file__))
# Wallpaper directory resolution: prioritize ~/Pictures/wallpapers, fallback to repo assets/wallpapers
USER_WP_DIR = os.path.expanduser("~/Pictures/wallpapers")

def find_repo_root():
    curr = SCRIPT_DIR
    while curr and curr != "/":
        if os.path.isdir(os.path.join(curr, "assets", "wallpapers")):
            return curr
        curr = os.path.dirname(curr)
    return os.path.expanduser("~/custom")

REPO_ROOT = find_repo_root()
REPO_WP_DIR = os.path.join(REPO_ROOT, "assets", "wallpapers")

WALLPAPER_DIR = USER_WP_DIR if os.path.isdir(USER_WP_DIR) else (REPO_WP_DIR if os.path.isdir(REPO_WP_DIR) else USER_WP_DIR)
STATE_FILE = os.path.join(WALLPAPER_DIR, ".current_wallpaper")

def get_wallpaper_list():
    exts = ("*.jpg", "*.jpeg", "*.png", "*.webp")
    files = []
    for ext in exts:
        files.extend(glob.glob(os.path.join(WALLPAPER_DIR, ext)))
    files.sort()
    return files

def get_current_wallpaper(files):
    if not files:
        return None
    if os.path.isfile(STATE_FILE):
        try:
            with open(STATE_FILE, "r") as f:
                name = f.read().strip()
                for fp in files:
                    if os.path.basename(fp) == name:
                        return fp
        except Exception:
            pass
    return files[0]

def _validate_wallpaper_path(filepath: str) -> str:
    if not filepath or not isinstance(filepath, str):
        raise ValueError(f"Wallpaper file not found: {filepath}")
    resolved = os.path.realpath(filepath)
    if not re.match(r"^/[\w ./()@+\[\],~'-]+\.[A-Za-z0-9]{2,5}$", resolved):
        raise ValueError(f"Invalid wallpaper path: {filepath}")
    if os.path.splitext(resolved)[1].lower() not in {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".avif"}:
        raise ValueError(f"Unsupported wallpaper format: {filepath}")
    if not os.path.isfile(resolved):
        raise ValueError(f"Wallpaper file not found: {filepath}")
    return resolved


def set_wallpaper(filepath):
    try:
        resolved_path = _validate_wallpaper_path(filepath)
    except ValueError as err:
        print(f"Error: {err}")
        return

    filename = os.path.basename(resolved_path)
    print(f"✿ Applying wallpaper: {filename}")

    # Record current wallpaper state
    try:
        with open(STATE_FILE, "w") as f:
            f.write(filename)
    except Exception:
        pass

    # 1. Ensure wallpaper daemon is running (awww or swww)
    cmd = "awww" if shutil.which("awww") else ("swww" if shutil.which("swww") else None)
    daemon_cmd = f"{cmd}-daemon" if cmd else None

    if cmd:
        check = subprocess.run([cmd, "query"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if check.returncode != 0 and daemon_cmd:
            subprocess.Popen([daemon_cmd], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            time.sleep(0.6)

        # Smooth 45-degree wipe transition
        subprocess.run([
            cmd, "img",
            "--transition-type", "wipe",
            "--transition-angle", "45",
            "--transition-step", "90",
            "--transition-fps", "60",
            "--",
            resolved_path,
        ], stderr=subprocess.DEVNULL)

    # 2. Update GNOME settings for consistency
    if shutil.which("gsettings"):
        uri = Path(resolved_path).as_uri()
        subprocess.run(["gsettings", "set", "org.gnome.desktop.background", "picture-uri", uri], stderr=subprocess.DEVNULL)
        subprocess.run(["gsettings", "set", "org.gnome.desktop.background", "picture-uri-dark", uri], stderr=subprocess.DEVNULL)

    # 3. Synchronize wallpaper for Hyprlock
    try:
        lock_wp = os.path.expanduser("~/.config/hypr/wallpaper_effects/.wallpaper_current")
        os.makedirs(os.path.dirname(lock_wp), exist_ok=True)
        shutil.copy2(resolved_path, lock_wp)
    except Exception:
        pass

def main():
    action = sys.argv[1] if len(sys.argv) > 1 else "next"
    if action == "set" and len(sys.argv) > 2:
        set_wallpaper(sys.argv[2])
        return
    if os.path.isfile(action):
        set_wallpaper(action)
        return

    files = get_wallpaper_list()
    if not files:
        print(f"No wallpapers found in {WALLPAPER_DIR}")
        return

    curr = get_current_wallpaper(files)
    idx = files.index(curr) if curr in files else 0

    if action == "next":
        idx = (idx + 1) % len(files)
        set_wallpaper(files[idx])
    elif action == "prev":
        idx = (idx - 1 + len(files)) % len(files)
        set_wallpaper(files[idx])
    elif action == "current":
        set_wallpaper(files[idx])
    elif action == "random":
        import random
        set_wallpaper(random.choice(files))
    else:
        print(f"Unknown action: {action}. Use next, prev, current, random, or pass an image path.")

if __name__ == "__main__":
    main()
