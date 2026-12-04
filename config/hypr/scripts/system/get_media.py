#!/usr/bin/env python3
# get_media.py — MPRIS music status module for Waybar.
import html
import json
import select
import signal
import subprocess
import sys
import time


def format_media_payload(line: str) -> str:
    """Format a playerctl metadata line into a Waybar JSON string."""
    stripped = (line or "").strip()
    if not stripped:
        return json.dumps({"text": "", "tooltip": "", "class": "stopped"}, ensure_ascii=False)

    parts = stripped.split("\t")
    status = parts[0] if len(parts) > 0 else "Stopped"
    raw_title = parts[1] if len(parts) > 1 else ""
    raw_artist = parts[2] if len(parts) > 2 else ""

    if not status or status == "Stopped" or (not raw_title and status != "Playing"):
        return json.dumps({"text": "", "tooltip": "", "class": "stopped"}, ensure_ascii=False)

    # Unescape HTML entities from browser MPRIS (e.g. &amp;, &#39;, &#x27;)
    if raw_title:
        raw_title = html.unescape(raw_title)
    if raw_artist:
        raw_artist = html.unescape(raw_artist)

    # Truncate cleanly by Unicode codepoints (never slice multi-byte UTF-8 bytes)
    max_len = 20
    if raw_title:
        title = raw_title[:max_len] + ("…" if len(raw_title) > max_len else "")
    else:
        title = "Playing" if status == "Playing" else "Paused"

    if status == "Playing":
        icon = ""
        cls = "playing"
    elif status == "Paused":
        icon = "󰐎"
        cls = "paused"
    else:
        return json.dumps({"text": "", "tooltip": "", "class": "stopped"}, ensure_ascii=False)

    # NOTE: Output raw unescaped text because Waybar's custom module has "escape": true,
    # which uses GLib/Pango g_markup_escape_text to safely escape markup entities without double-escaping.
    return json.dumps({
        "text": f"{icon} {title}",
        "tooltip": "",
        "class": cls,
    }, ensure_ascii=False)


def read_media_once() -> str:
    try:
        res = subprocess.run(
            ["playerctl", "metadata", "--format", "{{status}}\t{{title}}\t{{artist}}"],
            capture_output=True, text=True, errors="replace", timeout=1
        )
        line = res.stdout.strip()
    except Exception:
        line = ""
    return format_media_payload(line)


def follow_media():
    """Stream playerctl metadata updates continuously for Waybar."""
    running = True
    active_proc = None
    last_payload = None
    stopped_payload = format_media_payload("")

    def handle_stop(signum, frame):
        nonlocal running
        running = False
        if active_proc is not None:
            try:
                active_proc.terminate()
            except Exception:
                pass

    signal.signal(signal.SIGTERM, handle_stop)
    signal.signal(signal.SIGINT, handle_stop)

    while running:
        try:
            active_proc = subprocess.Popen(
                ["playerctl", "-F", "metadata", "--format", "{{status}}\t{{title}}\t{{artist}}"],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                errors="replace",
                bufsize=1,
            )
            ready, _, _ = select.select([active_proc.stdout], [], [], 0.25)
            if not ready and last_payload != stopped_payload:
                last_payload = stopped_payload
                print(stopped_payload, flush=True)

            while running:
                line = active_proc.stdout.readline()
                if line == "":
                    break
                payload = format_media_payload(line)
                if payload != last_payload:
                    last_payload = payload
                    print(payload, flush=True)
        except BrokenPipeError:
            break
        except Exception:
            if last_payload != stopped_payload:
                last_payload = stopped_payload
                try:
                    print(stopped_payload, flush=True)
                except BrokenPipeError:
                    break
        finally:
            if active_proc is not None:
                try:
                    if active_proc.poll() is None:
                        active_proc.terminate()
                        active_proc.wait(timeout=1.0)
                    else:
                        active_proc.wait(timeout=1.0)
                except Exception:
                    try:
                        active_proc.kill()
                        active_proc.wait(timeout=0.5)
                    except Exception:
                        pass
                active_proc = None

        if running:
            if last_payload != stopped_payload:
                last_payload = stopped_payload
                try:
                    print(stopped_payload, flush=True)
                except BrokenPipeError:
                    break
            time.sleep(2.0)


def main():
    if "--follow" in sys.argv[1:]:
        follow_media()
    else:
        print(read_media_once())


if __name__ == "__main__":
    main()
