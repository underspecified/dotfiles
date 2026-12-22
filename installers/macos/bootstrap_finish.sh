#!/usr/bin/env bash
# Usage: bash bootstrap_macos_phase2.sh
#
# Phase 2 of a fresh-Mac bootstrap. Assumes phase 1 has already run
# (Xcode CLT, Homebrew, 1Password signed in with SSH agent enabled,
# lnk installed) and this repo is cloned at ~/.config/lnk with symlinks
# already restored by `lnk init -r`.
#
# Auto-invoked by repo-root bootstrap.sh when run on macOS.
set -euo pipefail

# shellcheck source=SCRIPTDIR/../lib.sh
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/../lib.sh"

REPO_DIR="${REPO_DIR:-$HOME/.config/lnk}"
BREWFILE="${BREWFILE:-$HOME/.homebrew/Brewfile}"
ALL_DIR="${REPO_DIR}/installers/all"
MACOS_DIR="${REPO_DIR}/installers/macos"

check_preconditions() {
  [[ "$(uname -s)" == "Darwin" ]] || die "phase 2 is macOS-only"
  command -v brew >/dev/null 2>&1 || die "Homebrew not found — run phase 1 first"
  command -v lnk >/dev/null 2>&1 || die "lnk not found — run phase 1 first"
  [[ -d "${REPO_DIR}" ]] || die "repo not found at ${REPO_DIR}"
  [[ -f "${BREWFILE}" ]] || die "Brewfile not found at ${BREWFILE}"
  if ! ssh-add -l >/dev/null 2>&1; then
    warn "ssh-add -l returned no keys — 1Password SSH agent may not be active"
    warn "continuing, but git pushes and private clones may fail"
  fi
}

install_brewfile() {
  log "Installing packages from Brewfile (this takes a while)"
  # --no-upgrade: install what's missing, never move an installed formula
  # (the hook formatters among them) to a newer release. Upgrade deliberately.
  brew bundle --no-upgrade --file="${BREWFILE}"
}

fix_font_weights() {
  # The font cask ships iMWriting Quat Bold with usWeightClass=400, so Zed
  # renders Regular as bold. Every `brew upgrade` of the cask restores the stock
  # files (10/6), so re-patch after the Brewfile. Idempotent.
  log "Patching iMWriting Quat Bold weight metadata"
  uv run "${ALL_DIR}/fix_imwriting_quat_weights.py" >/dev/null \
    || warn "iMWriting Quat weight patch failed (Zed may render Regular as bold)"
}

setup_touchid_sudo() {
  # TouchID for sudo (incl. tmux/non-TTY) — needed for /good-morning's good-night
  # arm step. Runs after the Brewfile so pam-reattach is already installed.
  log "Enabling TouchID for sudo (tmux-aware)"
  bash "${MACOS_DIR}/setup_touchid_sudo.sh" || warn "TouchID-for-sudo setup failed (continuing)"
}

run_all_installers() {
  log "Running cross-platform installers from ${ALL_DIR}"
  local script
  for script in \
    "${ALL_DIR}/install_claude_code.sh" \
    "${ALL_DIR}/install_otelcol.sh" \
    "${ALL_DIR}/install_btop.sh"; do
    if [[ -x "${script}" ]]; then
      log "  $(basename "${script}")"
      bash "${script}" || warn "failed: $(basename "${script}")"
    else
      warn "skipping: ${script} (missing or not executable)"
    fi
  done
}

link_1password_agent_dir() {
  # .ssh/config references ~/.1password/agent.sock (a convention that works
  # natively on Linux). On macOS the actual socket lives inside 1P's sandboxed
  # Group Containers directory, so a symlink is required to bridge the paths.
  # By the time phase 2 runs, 1Password has been launched (the user signed in
  # during phase 1), so the container dir exists and we can detect it
  # dynamically rather than hardcoding the Apple Team ID.
  local link="${HOME}/.1password"
  if [[ -e "${link}" && ! -L "${link}" ]]; then
    warn "${link} exists but is not a symlink — leaving alone"
    return
  fi
  local base="${HOME}/Library/Group Containers"
  local container
  container="$(/usr/bin/find "${base}" -maxdepth 2 -type d -name '*.1password' 2>/dev/null | head -1)"
  if [[ -z "${container}" || ! -d "${container}/t" ]]; then
    warn "1Password container dir not found under ${base}"
    warn "Launch 1Password once, then create the symlink manually:"
    warn "  ln -sfn \"\$(ls -d ~/Library/Group\\ Containers/*.1password)/t\" ~/.1password"
    return
  fi
  log "Linking ${link} → ${container}/t"
  symlink_force "${container}/t" "${link}"
}

pull_private_configs_from_1password() {
  log "Pulling private config overlays from 1Password"
  if ! command -v op >/dev/null 2>&1; then
    warn "op CLI missing — skipping 1P config pull"
    return
  fi
  # Not `op whoami`: it fails in every new session without asking. The pulls
  # below ask the 1Password app for authorization themselves.
  if [[ -z "$(op account list 2>/dev/null)" ]]; then
    warn "op CLI has no account — skipping 1P config pull"
    warn "  turn on 1Password → Settings → Developer → Integrate with 1Password CLI"
    warn "  then run:"
    warn "    bash ${ALL_DIR}/ssh-config-hri-jp.sh"
    warn "    bash ${ALL_DIR}/ssh-config-honda.sh"
    warn "    bash ${ALL_DIR}/git-identity-hri-jp.sh"
    return
  fi
  # Defaults to the work (hri_jp) profile. For a personal-only machine,
  # swap to ssh-config-underspecified.sh + git-identity-underspecified.sh.
  bash "${ALL_DIR}/ssh-config-hri-jp.sh" \
    || warn "failed to pull ssh-config-hri-jp"
  bash "${ALL_DIR}/ssh-config-honda.sh" \
    || warn "failed to pull ssh-config-honda"
  bash "${ALL_DIR}/git-identity-hri-jp.sh" \
    || warn "failed to pull git-identity-work"
}

run_claude_bootstrap() {
  # ~/.claude/bootstrap.sh chains the per-area scripts (statusline, skills,
  # MCP, patches). Safe to re-run -- each child handles missing-vs-existing
  # state on its own (clone-or-pull, register-if-not-registered, etc.).
  local script="${HOME}/.claude/bootstrap.sh"
  if [[ ! -e "${script}" ]]; then
    warn "skipping Claude bootstrap: ${script} not found (lnk symlinks restored?)"
    return
  fi
  log "Running Claude bootstrap (statusline, skills, MCP, patches)"
  bash "${script}" || warn "Claude bootstrap had failures (continuing)"
}

start_services() {
  log "Starting background services"
  local svc
  for svc in yabai skhd borders darkman; do
    if brew list "${svc}" >/dev/null 2>&1; then
      log "  brew services start ${svc}"
      brew services start "${svc}" || warn "failed to start ${svc}"
    fi
  done
}

print_manual_checklist() {
  cat <<'EOF'

  ──────────────────────────────────────────────────────────────
  Phase 2 complete. Remaining manual steps:

  System Settings → Privacy & Security:
    • Accessibility:       yabai, skhd, Karabiner-Elements, Alfred/BTT
    • Input Monitoring:    skhd, Karabiner-Elements
    • Screen Recording:    yabai (for window borders), kitty (if sharing)
    • Automation:          yabai, skhd (allow control of System Events)

  yabai scripting addition (if using yabai's SA features):
    sudo yabai --install-sa
    sudo yabai --load-sa

  Karabiner-Elements:
    Approve the virtual HID driver extension in
      System Settings → Privacy & Security → allow driver from "Fumihiko Takayama"
    then reboot if prompted.

  Login Items (System Settings → General → Login Items):
    Add: 1Password, Alfred/Raycast, Karabiner-Elements, darkman

  Shell:
    chsh -s $(brew --prefix)/bin/zsh
    Confirm $ZDOTDIR points to ~/.config/zsh

  Fonts:
    Verify iMWriting* Nerd Fonts rendered in kitty + i3lock.

  Verify:
    lnk status          # symlinks healthy?
    lnk doctor          # any broken links?
    brew bundle check --file=~/.config/lnk/Brewfile
  ──────────────────────────────────────────────────────────────
EOF
}

render_ui() {
  # Materialize kitty/zed font config from the host display profile (the .in
  # templates → gitignored real files). Symlinks are restored before phase 2,
  # so render_ui_config + the templates + tank.env are already in place.
  local r="${HOME}/.local/bin/render_ui_config"
  if [[ -x "$r" ]]; then
    "$r" || warn "render_ui_config failed (kitty/zed fonts not materialized)"
  else
    warn "render_ui_config not found — run it manually after lnk pull"
  fi
}

main() {
  check_preconditions
  install_brewfile
  fix_font_weights
  setup_touchid_sudo
  render_ui
  run_all_installers
  link_1password_agent_dir
  pull_private_configs_from_1password
  run_claude_bootstrap
  start_services
  print_manual_checklist
}

main "$@"
