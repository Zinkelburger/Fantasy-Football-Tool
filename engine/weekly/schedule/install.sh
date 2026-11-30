#!/usr/bin/env bash
# Install (or remove) the in-season systemd USER timers. Run it yourself; no
# agent runs it. Nothing here needs root, and nothing writes to ESPN.
#
#   engine/weekly/schedule/install.sh            # show what would happen
#   engine/weekly/schedule/install.sh --apply    # install + enable the timers
#   engine/weekly/schedule/install.sh --remove   # disable + delete them; offers to restore a backup
#   engine/weekly/schedule/install.sh --restore [DIR]   # put back units --apply backed up
#
# --apply first copies any older ff-inseason units it replaces (the 2026
# fixed-day timers and ff-inseason@.service, which are not in the repo any
# more) into $DEST/ff-inseason-backup-<date-time>/, with the list of timers
# that were enabled, so the change can be undone with --restore.
#
# User timers run only while you are logged in. To run them while logged out
# (lingering), run once yourself: loginctl enable-linger "$USER"
#
# Optional phone pushes: put NTFY_TOPIC=<long random topic> (and optionally
# NTFY_SERVER=https://your.server) in engine/weekly/.env. That file is
# gitignored; never commit the topic. Generate one with
#   python3 -c "import secrets; print(secrets.token_urlsafe(32))"
# notify.py refuses short or guessable topics.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/../../.." && pwd)"
DEST="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
SYSTEMCTL="${SYSTEMCTL:-systemctl}"      # overridable for the offline test
TIMERS=(ff-inseason-gate ff-inseason-tue)
# Units from the 2026 fixed-day layout; --apply backs them up, then removes them.
OLD_TIMERS=(ff-inseason-thu ff-inseason-sun-early ff-inseason-sun-late ff-inseason-mon)
OLD_UNITS=("${OLD_TIMERS[@]/%/.timer}" "ff-inseason@.service")
MODE="${1:-}"

latest_backup() { ls -1d "$DEST"/ff-inseason-backup-* 2>/dev/null | sort | tail -1; }

backup_old() {
  local found=() u dir
  for u in "${OLD_UNITS[@]}"; do if [[ -e "$DEST/$u" ]]; then found+=("$u"); fi; done
  [[ ${#found[@]} -gt 0 ]] || return 0
  dir="$DEST/ff-inseason-backup-$(date +%Y%m%d-%H%M%S)"
  mkdir -p "$dir"
  for u in "${found[@]}"; do
    cp -p "$DEST/$u" "$dir/$u"
    if [[ "$u" == *.timer ]] && $SYSTEMCTL --user is-enabled "$u" >/dev/null 2>&1; then echo "$u" >> "$dir/enabled.txt"; fi
  done
  echo "Backed up ${#found[@]} older unit(s) to $dir (undo: $0 --restore $dir)"
}

restore() {
  local dir="${1:-$(latest_backup)}" u
  if [[ -z "$dir" || ! -d "$dir" ]]; then echo "no backup to restore in $DEST" >&2; exit 1; fi
  for u in "$dir"/*.timer "$dir"/*.service; do if [[ -e "$u" ]]; then cp -p "$u" "$DEST/"; fi; done
  $SYSTEMCTL --user daemon-reload
  if [[ -f "$dir/enabled.txt" ]]; then
    while read -r u; do $SYSTEMCTL --user enable --now "$u"; done < "$dir/enabled.txt"
  fi
  echo "Restored the units in $dir"
}

case "$MODE" in
  --apply)
    if [[ ! -x "$REPO/.venv-league-sim/bin/python" ]]; then
      echo "missing $REPO/.venv-league-sim/bin/python; create the venv first" >&2
      exit 1
    fi
    mkdir -p "$DEST"
    backup_old
    for t in "${OLD_TIMERS[@]}"; do $SYSTEMCTL --user disable --now "$t.timer" 2>/dev/null || true; rm -f "$DEST/$t.timer"; done
    rm -f "$DEST/ff-inseason@.service"
    for t in "${TIMERS[@]}"; do
      sed "s|@REPO@|$REPO|g" "$HERE/$t.service" > "$DEST/$t.service"
      cp "$HERE/$t.timer" "$DEST/$t.timer"
    done
    $SYSTEMCTL --user daemon-reload
    for t in "${TIMERS[@]}"; do $SYSTEMCTL --user enable --now "$t.timer"; done
    $SYSTEMCTL --user list-timers 'ff-inseason-*' || true
    echo "Installed. Check a decision without running anything:"
    echo "  $REPO/.venv-league-sim/bin/python $REPO/engine/weekly/schedule/kickoff_gate.py lint --dry-run"
    echo "These run only while you are logged in; to run them logged out: loginctl enable-linger \"\$USER\""
    ;;
  --remove)
    for t in "${TIMERS[@]}"; do
      $SYSTEMCTL --user disable --now "$t.timer" 2>/dev/null || true
      rm -f "$DEST/$t.timer" "$DEST/$t.service"
    done
    $SYSTEMCTL --user daemon-reload
    echo "Removed."
    b="$(latest_backup)"
    if [[ -n "$b" ]]; then
      if [[ -t 0 ]]; then
        read -r -p "Restore the older units backed up in $b? [y/N] " ans
        if [[ "$ans" == [yY]* ]]; then restore "$b"; fi
      else
        echo "Older units are backed up in $b; restore them with: $0 --restore $b"
      fi
    fi
    ;;
  --restore)
    restore "${2:-}"
    ;;
  *)
    echo "Dry run (pass --apply to install, --remove to uninstall, --restore [DIR] to undo). Would:"
    for u in "${OLD_UNITS[@]}"; do
      if [[ -e "$DEST/$u" ]]; then echo "  back up and remove older $DEST/$u"; fi
    done
    for t in "${TIMERS[@]}"; do
      echo "  write $DEST/$t.service with REPO=$REPO, copy $DEST/$t.timer, systemctl --user enable --now $t.timer"
    done
    echo "  systemctl --user daemon-reload"
    echo "  (timers run only while logged in; for logged out: loginctl enable-linger \"\$USER\")"
    ;;
esac
