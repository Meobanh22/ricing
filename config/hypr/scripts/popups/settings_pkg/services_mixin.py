#!/usr/bin/env python3
# settings_pkg/services_mixin.py — Asset loading and hardware/system polling for Settings.

import json
import os
import subprocess
import threading

import cairo
from gi.repository import GLib

from services.audio import AudioService
from services.bluetooth import BluetoothService
from services.brightness import BrightnessService
from services.power import PowerService
from settings_pkg.constants import CACHE_FILE, SYSTEM_DIR
from ui_core import resolve_asset


class SettingsServicesMixin:
    """Asset resolution and hardware/media/notification polling."""

    def load_assets(self):
        def load_png(*names):
            for name in names:
                p = resolve_asset(name)
                if p:
                    try:
                        return cairo.ImageSurface.create_from_png(p)
                    except Exception:
                        pass
            return None

        self.asset_bow = load_png("serena_ribbon_bow_clean.png", "serena_ribbon_bow.png")
        self.asset_heart = load_png("serena_heart_button_clean.png", "serena_heart_button.png")
        self.asset_hinge = load_png("serena_hinge.png")
        self.asset_map = load_png("serena_kalos_map.png")
        self.asset_guide = load_png("serena_dendemille_guide.png")

    def _collect_service_snapshot(self):
        snapshot = {}
        try:
            snapshot["volume"] = AudioService.get_volume()
            snapshot["is_muted"] = AudioService.is_muted()
        except Exception:
            pass
        try:
            snapshot["brightness"] = BrightnessService.get_brightness()
        except Exception:
            pass
        try:
            snapshot["bt_enabled"] = BluetoothService.is_enabled()
        except Exception:
            pass
        try:
            snapshot["power_mode"] = PowerService.get_power_mode()
        except Exception:
            pass
        ime_val = self._read_ime()
        if ime_val is not None:
            snapshot["ime_text"] = ime_val
        snapshot["wifi_ssid"] = self._read_wifi()
        media_status, media_title, media_artist = self._read_media()
        snapshot["media_status"] = media_status
        snapshot["media_title"] = media_title
        snapshot["media_artist"] = media_artist
        snapshot["notifications"] = self._read_notifications()
        return snapshot

    def _apply_service_snapshot(self, snapshot):
        changed = False
        for key, val in snapshot.items():
            if getattr(self, key, None) != val:
                setattr(self, key, val)
                changed = True
        return changed

    def refresh_all_services(self):
        snapshot = self._collect_service_snapshot()
        self._apply_service_snapshot(snapshot)

    def refresh_all_services_async(self):
        if getattr(self, "_polling", False):
            return
        self._polling = True

        def worker():
            try:
                snapshot = self._collect_service_snapshot()
            except Exception:
                snapshot = {}

            def apply_snapshot():
                try:
                    if snapshot and self._apply_service_snapshot(snapshot):
                        self.queue_draw()
                finally:
                    self._polling = False
                return False

            try:
                GLib.idle_add(apply_snapshot)
            except Exception:
                self._polling = False

        threading.Thread(target=worker, daemon=True).start()

    def _read_ime(self):
        ime_sh = os.path.join(SYSTEM_DIR, "get_ime.sh")
        if os.path.exists(ime_sh):
            try:
                out = subprocess.check_output([ime_sh], text=True, timeout=1).strip()
                if "VIE" in out or "Tiếng Việt" in out:
                    return "Vietnamese"
                elif "ENG" in out:
                    return "English"
            except Exception:
                pass
        return None

    def update_ime(self):
        val = self._read_ime()
        if val is not None:
            self.ime_text = val

    def _read_wifi(self):
        try:
            res = subprocess.run(
                ["nmcli", "-t", "-f", "active,ssid", "dev", "wifi", "list", "--rescan", "no"],
                capture_output=True,
                text=True,
                timeout=1,
            )
            active_ssid = None
            for line in res.stdout.strip().split("\n"):
                if line.startswith("yes:"):
                    active_ssid = line.split(":", 1)[1]
                    break
            return active_ssid if active_ssid else "Offline"
        except Exception:
            return "Offline"

    def update_wifi(self):
        self.wifi_ssid = self._read_wifi()

    def _read_media(self):
        try:
            stat = subprocess.check_output(["playerctl", "status"], text=True, timeout=1).strip()
            media_status = stat if stat else "Stopped"
            if media_status in ("Playing", "Paused"):
                t = subprocess.check_output(["playerctl", "metadata", "--format", "{{title}}"], text=True, timeout=1).strip()
                a = subprocess.check_output(["playerctl", "metadata", "--format", "{{artist}}"], text=True, timeout=1).strip()
                return media_status, (t if t else "Playing"), (a if a else "Unknown Artist")
            return media_status, "No music playing", ""
        except Exception:
            return "Stopped", "No music playing", ""

    def update_media(self):
        self.media_status, self.media_title, self.media_artist = self._read_media()

    def _read_notifications(self):
        if os.path.exists(CACHE_FILE):
            try:
                with open(CACHE_FILE, "r") as f:
                    return json.load(f)
            except Exception:
                return []
        return []

    def load_notifications(self):
        self.notifications = self._read_notifications()

    def periodic_poll(self):
        if self.anim_state == "open":
            self.refresh_all_services_async()
        return True
