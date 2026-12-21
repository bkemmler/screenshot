#!/bin/bash
# Reset the macOS permissions of screenshot after an update and start it again.
#
# Why: the builds are signed ad hoc, so macOS ties each permission to one build. After an
# update the switch in System Settings still shows "on", but it belongs to the old build and
# screenshot is asked again (or captures show only the desktop). This removes the stale
# entries for Screen Recording, Accessibility and Input Monitoring.
#
# Usage:   bash macos-reset-permissions.sh [/path/to/screenshot.app]
#          Without a path it takes /Applications/screenshot.app, otherwise the copy Spotlight finds.
# Output:  one line per step on the terminal; exit code 0 = all reset, 1 = an error (see the lines).
# Needs:   macOS; no admin rights.
set -u

BUNDLE_ID="one.mqc.screenshot"
SERVICES=(ScreenCapture Accessibility ListenEvent)  # Screen Recording, Accessibility, Input Monitoring

log() { printf '%s %s\n' "$(date '+%H:%M:%S')" "$*"; }

if [ "$(uname -s)" != "Darwin" ]; then
    log "ERROR: this script is for macOS only (tccutil does not exist on $(uname -s))."
    exit 1
fi

# --- find the app -------------------------------------------------------------------------
app="${1:-}"
if [ -z "$app" ]; then
    found=$(mdfind "kMDItemCFBundleIdentifier == '$BUNDLE_ID'")
    if [ -d /Applications/screenshot.app ]; then
        app=/Applications/screenshot.app
    else
        app=$(printf '%s\n' "$found" | head -n 1)
    fi
    if [ "$(printf '%s\n' "$found" | grep -c .)" -gt 1 ]; then
        log "NOTE: several copies of screenshot.app found; keep only one, each copy is its own app for macOS:"
        printf '%s\n' "$found" | sed 's/^/      /'
    fi
fi
app="${app%/}"
if [ ! -d "$app" ]; then
    log "ERROR: screenshot.app not found. Pass its path: bash $0 /path/to/screenshot.app"
    exit 1
fi
id=$(defaults read "$app/Contents/Info" CFBundleIdentifier 2>&1)
if [ "$id" != "$BUNDLE_ID" ]; then
    log "ERROR: $app has the bundle identifier '$id', expected $BUNDLE_ID."
    exit 1
fi
log "App: $app"

# --- quit it, a running copy keeps the old state ----------------------------------------
if pgrep -f "$app/Contents/MacOS/" >/dev/null; then
    log "Quitting screenshot ..."
    osascript -e "quit app id \"$BUNDLE_ID\"" >/dev/null 2>&1
    for _ in 1 2 3 4 5 6 7 8 9 10; do
        pgrep -f "$app/Contents/MacOS/" >/dev/null || break
        sleep 0.5
    done
    if pgrep -f "$app/Contents/MacOS/" >/dev/null; then
        log "screenshot did not quit within 5 s, ending it"
        pkill -f "$app/Contents/MacOS/"
        sleep 1
    fi
fi

# --- reset the permissions --------------------------------------------------------------
failed=0
for service in "${SERVICES[@]}"; do
    if out=$(tccutil reset "$service" "$BUNDLE_ID" 2>&1); then
        log "OK: $service reset"
    else
        log "ERROR: $service could not be reset: $out"
        failed=1
    fi
done

# --- start it again ---------------------------------------------------------------------
if ! out=$(open "$app" 2>&1); then
    log "ERROR: could not start $app: $out"
    exit 1
fi
log "screenshot started. Allow Screen Recording when macOS asks (Accessibility and Input"
log "Monitoring only if you use Steps), then quit screenshot from the tray and start it once more."
exit $failed
