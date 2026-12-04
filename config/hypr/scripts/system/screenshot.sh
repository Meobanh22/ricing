#!/usr/bin/env bash
# screenshot.sh — Screenshot capture tool using grim and slurp.

DIR="$HOME/Pictures/Screenshots"
mkdir -p "$DIR"
NAME="screenshot_$(date +%Y%m%d_%H%M%S).png"
FILE="$DIR/$NAME"

MODE=${1:-area}

case "$MODE" in
    area)
        # Capture selected area (Super + Shift + S or PrintScreen)
        GEOM="$(slurp 2>/dev/null)"
        if [[ -z "$GEOM" ]]; then
            exit 0
        fi
        grim -g "$GEOM" - | tee "$FILE" | wl-copy --type image/png
        if [[ ! -s "$FILE" ]]; then
            rm -f "$FILE"
        fi
        ;;
    edit)
        # Capture selected area and open in Swappy editor
        GEOM="$(slurp 2>/dev/null)"
        if [[ -z "$GEOM" ]]; then
            exit 0
        fi
        grim -g "$GEOM" - | swappy -f -
        ;;
    full)
        # Capture fullscreen
        grim "$FILE"
        wl-copy --type image/png < "$FILE"
        ;;
esac
