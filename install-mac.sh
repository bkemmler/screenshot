#!/bin/bash
# Install or update screenshot.app on a Mac from the latest GitHub release.
#
# Usage:   curl -fsSL https://raw.githubusercontent.com/bkemmler/screenshot/main/install-mac.sh | bash
#
# Why:     the builds are signed ad hoc (no Apple developer account). A browser marks its downloads
#          with com.apple.quarantine, and macOS then blocks the first start; curl does not. Gatekeeper
#          itself stays on, and nothing here needs or accepts sudo.
# Does:    downloads the .dmg, checks the app (signature, bundle identifier, version), quits a running
#          screenshot, replaces the installed screenshot.app, resets its macOS permissions after an
#          update and starts it. If a step fails, the installed version stays.
#          Captures, settings and the autostart entry are never touched.
# Output:  terminal and ~/Library/Logs/screenshot-install.log; exit code 0 = done, 1 = error.
# Where:   /Applications; without write access there (no administrator), or if screenshot.app is
#          already there, the user's own ~/Applications.
# Needs:   Apple Silicon, macOS 15 or newer. Runs with bash 3.2.
#
# Everything is in functions and starts in the last line, so a broken download runs nothing.
set -u -o pipefail

REPO="https://github.com/bkemmler/screenshot"
BUNDLE_ID="one.mqc.screenshot"
PROCESS="screenshot"
APPS="/Applications"  # or ~/Applications, see choose_folder, which also sets the next three
APP=""
NEW=""
OLD=""
LOG="$HOME/Library/Logs/screenshot-install.log"
TMP=""
MOUNT=""

say() { printf '%s %s\n' "$(date '+%H:%M:%S')" "$*"; }

fail() {
    say "ERROR: $*"
    [ "$LOG" = /dev/null ] || say "Log: $LOG"
    exit 1
}

# value <app> <key>: an entry of its Info.plist, empty if there is none
value() { plutil -extract "$2" raw -o - "$1/Contents/Info.plist" 2>/dev/null || true; }

running() { pgrep -x -U "$(id -u)" "$PROCESS" >/dev/null; }

# Runs whenever the script ends, also after Ctrl+C: puts the old app back if the swap was interrupted.
cleanup() {
    trap '' HUP INT TERM PIPE
    if [ -d "$OLD" ] && [ ! -e "$APP" ]; then
        if mv "$OLD" "$APP"; then
            say "The installed version was put back."
        else
            say "ERROR: the installed version could not be put back. It is in $OLD, rename it to $APP."
        fi
    fi
    rm -rf "$NEW"
    if [ -n "$MOUNT" ]; then
        hdiutil detach "$MOUNT" >/dev/null 2>&1 || hdiutil detach -force "$MOUNT" >/dev/null 2>&1
    fi
    [ -z "$TMP" ] || rm -rf "$TMP"
}

# One copy only: an app that is already installed is updated where it is.
choose_folder() {
    local own="$HOME/Applications"
    if [ ! -e "$APPS/screenshot.app" ] && { [ ! -w "$APPS" ] || [ -d "$own/screenshot.app" ]; }; then
        [ -w "$APPS" ] || say "NOTE: no write access to $APPS, using $own instead."
        APPS="$own"
        mkdir -p "$APPS" && [ -w "$APPS" ] || fail "no write access to $APPS either."
    elif [ ! -w "$APPS" ]; then
        fail "screenshot.app is in $APPS, but this account may not change it there. Ask an administrator to" \
             "delete it, then run this command again: it installs into $own."
    fi
    APP="$APPS/screenshot.app"
    NEW="$APPS/.screenshot.app.new"  # in the same folder, so that putting it in place is a mere rename
    OLD="$APPS/.screenshot.app.old"
}

quit_app() {
    local error _
    running || return 0
    say "Quitting screenshot ..."
    # not pkill: only a normal Quit lets the editor save open annotations
    error=$(osascript -e "quit app id \"$BUNDLE_ID\"" 2>&1) || say "macOS says: $error"
    for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20; do
        running || return 0
        sleep 0.5
    done
    fail "screenshot is still running. Quit it from its menu bar icon and run this command again." \
         "Nothing was changed."
}

install() {
    local url tag_pattern version installed major dmg source got service error denied
    denied="If macOS refused it: allow your terminal program in System Settings > Privacy & Security > App Management, then run this command again."

    # --- 1. system -------------------------------------------------------------------------
    [ "$(uname -s)" = Darwin ] || fail "this script is for macOS only."
    [ "$(id -u)" -ne 0 ] || fail "run this command without sudo."
    [ "$(sysctl -n hw.optional.arm64 2>/dev/null)" = 1 ] || fail "screenshot needs a Mac with Apple Silicon."
    major=$(sw_vers -productVersion)
    major=${major%%.*}
    [ "$major" -ge 15 ] 2>/dev/null || fail "screenshot needs macOS 15 or newer."
    choose_folder

    trap cleanup EXIT
    if [ -d "$OLD" ] && [ ! -e "$APP" ]; then  # an earlier run was killed between the two renames
        mv "$OLD" "$APP" || fail "an earlier update left the app in $OLD. Rename it to $APP."
    fi

    # --- 2. versions -----------------------------------------------------------------------
    url=$(curl -fsSL --retry 3 --connect-timeout 20 -o /dev/null -w '%{url_effective}' "$REPO/releases/latest") \
        || fail "could not reach $REPO/releases/latest."
    tag_pattern="^$REPO/releases/tag/v([0-9]+\.[0-9]+\.[0-9]+)\$"
    [[ "$url" =~ $tag_pattern ]] || fail "no valid version in the address of the latest release: $url"
    version=${BASH_REMATCH[1]}
    installed=""
    if [ -d "$APP" ]; then
        installed=$(value "$APP" CFBundleShortVersionString)
        installed=${installed:-unknown}
    fi
    if [ "$installed" = "$version" ]; then
        say "screenshot $version is already installed, nothing to do."
        return 0
    fi
    say "Installing screenshot $version (installed: ${installed:-none}) ..."

    # --- 3. download -----------------------------------------------------------------------
    TMP=$(mktemp -d "${TMPDIR:-/tmp}/screenshot-install.XXXXXX") || fail "could not create a temporary folder."
    dmg="screenshot_v${version}_macos.dmg"
    curl -fsSL --retry 3 --connect-timeout 20 -o "$TMP/$dmg" "$REPO/releases/download/v$version/$dmg" \
        || fail "could not download $dmg. Releases before 1.16.0 have no .dmg."
    mkdir "$TMP/mount" || fail "could not create a temporary folder."
    MOUNT="$TMP/mount"
    error=$(hdiutil attach -readonly -nobrowse -noautoopen -mountpoint "$MOUNT" "$TMP/$dmg" 2>&1) \
        || fail "could not open $dmg: $error"
    source="$MOUNT/screenshot.app"
    [ -d "$source" ] || fail "$dmg does not contain screenshot.app."

    # --- 4. copy and check -----------------------------------------------------------------
    rm -rf "$NEW"
    ditto "$source" "$NEW" || fail "could not copy the app to $APPS."
    codesign --verify --deep --strict "$NEW" || fail "the signature of the downloaded app is not valid."
    got=$(value "$NEW" CFBundleIdentifier)
    [ "$got" = "$BUNDLE_ID" ] || fail "the downloaded app has the bundle identifier '$got', expected $BUNDLE_ID."
    got=$(value "$NEW" CFBundleShortVersionString)
    [ "$got" = "$version" ] || fail "the downloaded app has the version '$got', expected $version."
    # some terminal programs mark downloads too; only this checked copy is released
    xattr -dr com.apple.quarantine "$NEW" 2>/dev/null
    if xattr -p com.apple.quarantine "$NEW" >/dev/null 2>&1; then
        fail "could not remove the download quarantine from the new app."
    fi

    # --- 5. and 6. quit and swap -----------------------------------------------------------
    quit_app
    if [ -d "$APP" ]; then
        rm -rf "$OLD"
        [ ! -e "$OLD" ] || fail "could not delete $OLD. $denied"
        mv "$APP" "$OLD" || fail "could not replace the installed app. $denied"
    fi
    mv "$NEW" "$APP" || fail "could not put the new app in place. $denied"
    rm -rf "$OLD" || say "NOTE: could not delete the previous version, please delete $OLD."

    # --- 7. permissions --------------------------------------------------------------------
    if [ -n "$installed" ]; then  # they belong to the old build: the switch shows "on", but does nothing
        for service in ScreenCapture Accessibility ListenEvent; do
            error=$(tccutil reset "$service" "$BUNDLE_ID" 2>&1) \
                || say "NOTE: could not reset the permission $service: $error"
        done
    fi

    # --- 8. start --------------------------------------------------------------------------
    say "screenshot $version is installed in $APPS."
    open "$APP" || say "NOTE: could not start it, please open it from $APPS."
    say "Its window lists the permissions macOS still wants, in System Settings > Privacy & Security:"
    say "  Screen & System Audio Recording: all captures"
    say "  Accessibility: Scrolling"
    say "  Input Monitoring: Steps, and Esc or a click to stop Scrolling"
    say "Switch them on, then quit screenshot and start it again."
    [ -z "$installed" ] || say "After every update macOS asks for them again, because the app is not signed by Apple."
}

main() {
    mkdir -p "${LOG%/*}" 2>/dev/null
    { : >> "$LOG"; } 2>/dev/null || LOG=/dev/null
    # ( ): only an explicit subshell runs its EXIT trap in every bash; -i: after Ctrl+C the cleanup is still logged
    (install) 2>&1 | tee -a -i "$LOG"
}

main
