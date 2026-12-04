#!/usr/bin/env python3
# test_get_media.py — Unit tests for Waybar MPRIS status formatter.

import json
import os
import sys
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SYSTEM_DIR = os.path.join(REPO_ROOT, "config", "hypr", "scripts", "system")
if SYSTEM_DIR not in sys.path:
    sys.path.insert(0, SYSTEM_DIR)

import get_media  # noqa: E402


class TestGetMediaPayload(unittest.TestCase):
    def test_empty_and_stopped(self):
        for raw in ("", "   ", "Stopped\tSong\tArtist"):
            data = json.loads(get_media.format_media_payload(raw))
            self.assertEqual(data["class"], "stopped")
            self.assertEqual(data["text"], "")

    def test_playing_with_html_entities(self):
        data = json.loads(get_media.format_media_payload("Playing\tTom &amp; Jerry&#39;s\tArtist"))
        self.assertEqual(data["class"], "playing")
        self.assertEqual(data["text"], " Tom & Jerry's")

    def test_paused_and_blank_title_fallback(self):
        paused = json.loads(get_media.format_media_payload("Paused\tTrack Title\tArtist"))
        self.assertEqual(paused["class"], "paused")
        self.assertEqual(paused["text"], "󰐎 Track Title")

        blank_playing = json.loads(get_media.format_media_payload("Playing\t\t"))
        self.assertEqual(blank_playing["class"], "playing")
        self.assertEqual(blank_playing["text"], " Playing")

    def test_unicode_truncation_at_20_codepoints(self):
        long_title = "Á" * 25
        data = json.loads(get_media.format_media_payload(f"Playing\t{long_title}\tArtist"))
        self.assertEqual(data["text"], f" {'Á' * 20}…")


if __name__ == "__main__":
    unittest.main()
