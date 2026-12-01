#!/bin/bash
# PreToolUse hook: git safety gate
#
# Responsibilities:
#   1. Rewrite `cd <dir> && git <args>` → `git -C <dir> <args>`
#      (avoids compound-expression permission failures)
#   2. Block `git commit` when a staged file exceeds GitHub's 100MB limit
#   3. Nag the model to review docs before `git commit` (non-blocking
#      reminder via additionalContext; commit still proceeds). Not for a
#      commit whose pathspec is only priorities.md files.
#   4. Block anything that swaps the live dotfiles tree (~/.config/lnk):
#      `gh pr checkout`, `git checkout|switch|stash|reset`
#
# Non-git Bash commands fall through (exit 0, no JSON output).

set -euo pipefail

INPUT=$(cat)
COMMAND=$(echo "${INPUT}" | jq -r '.tool_input.command // empty')
ORIGINAL="${COMMAND}"

# Fast path: not a git (or gh) command.
if [[ ! "${COMMAND}" =~ (^|[[:space:]]|&|\;)(git|gh)([[:space:]]|$) ]]; then
  exit 0
fi

deny() {
  jq -n --arg msg "$1" '{
    hookSpecificOutput: {
      hookEventName: "PreToolUse",
      permissionDecision: "deny",
      permissionDecisionReason: $msg
    }
  }'
  exit 0
}

# --- 0. Never swap the live dotfiles tree ---
# ~/.config/lnk is a live tree: every session on the box reads the files linked
# out of it. On 10/5 a forked review agent ran `gh pr checkout` there; every
# linked file vanished for a minute and Karabiner regenerated a blank config.
# Branch work belongs in a scratch clone or a `git worktree`, whose toplevel
# differs and so passes. Only a git/gh word in command position counts, so a
# commit message that mentions `git checkout` is not blocked. Scanning stops
# after the first line that leaves a quote open or starts a heredoc: what
# follows is a message or a body, not commands (10/9, a commit body line that
# began "git stash" was denied).
SWAP_RE='(^|&&|\|\||[;|(]|\$\()[[:space:]]*(git([[:space:]]+-C[[:space:]]+([^[:space:]]+))?[[:space:]]+(checkout|switch|stash|reset)|gh[[:space:]]+pr[[:space:]]+checkout)([[:space:]]|$)'
while IFS= read -r line; do
  dq="${line//\\\"/}" dq="${dq//[^\"]/}" sq="${line//[^\']/}"
  more=1
  if ((${#dq} % 2 || ${#sq} % 2)) || [[ "${line}" == *"<<"* ]]; then more=0; fi
  if [[ "${line}" =~ ${SWAP_RE} ]]; then
    dir="${BASH_REMATCH[4]:-}"
    if [[ -z "${dir}" && "${ORIGINAL}" =~ ^[[:space:]]*cd[[:space:]]+([^[:space:]\&\;|]+)[[:space:]]*\&\& ]]; then
      dir="${BASH_REMATCH[1]}"
    fi
    dir="${dir:-$(echo "${INPUT}" | jq -r '.cwd // empty')}"
    dir="${dir%\"}" dir="${dir#\"}" dir="${dir%\'}" dir="${dir#\'}"
    [[ "${dir}" == "~"* ]] && dir="${HOME}${dir#\~}"
    top="$(git -C "${dir:-.}" rev-parse --show-toplevel 2>/dev/null || true)"
    top="$(cd "${top:-/nonexistent}" 2>/dev/null && pwd -P || true)"
    live="$(cd "${HOME}/.config/lnk" 2>/dev/null && pwd -P || true)"
    if [[ -n "${top}" && "${top}" == "${live}" ]]; then
      deny "🛑 Blocked: this would swap the live dotfiles tree (${live}), which every session on this box reads. Use a scratch clone (git clone ${live} \"\${TMPDIR}/lnk-review\") or a git worktree. To unstage a file, use git restore --staged. If Eric needs it here, he runs it himself with !."
    fi
  fi
  ((more)) || break
done <<<"${ORIGINAL}"

# Pull the first line of the ORIGINAL, strip heredoc delimiter, for
# commit-intent detection (semantic check — must happen before rewrite).
CMD_LINE=$(echo "${ORIGINAL}" | head -1 | sed 's/<<.*//')

# --- Which repo is this commit actually touching? ---
# Both checks below inspect a working tree. Using the hook's own cwd is wrong
# whenever the command carries `git -C <dir>` — which CLAUDE.md actively
# prefers — so the size guard silently examined an unrelated index and passed
# vacuously. Honor `-C` first, then the payload's cwd, then $PWD.
strip_quotes() {
  local s="$1"
  s="${s%\"}"
  s="${s#\"}"
  s="${s%\'}"
  s="${s#\'}"
  echo "${s}"
}

REPO_DIR="$(echo "${INPUT}" | jq -r '.cwd // empty')"
if [[ "${CMD_LINE}" =~ git[[:space:]]+-C[[:space:]]+([^[:space:]]+) ]]; then
  REPO_DIR="$(strip_quotes "${BASH_REMATCH[1]}")"
fi
REPO_DIR="${REPO_DIR:-${PWD}}"
# Expand a leading ~ (the payload and command may both carry one).
[[ "${REPO_DIR}" == "~"* ]] && REPO_DIR="${HOME}${REPO_DIR#\~}"

# --- Find doc files in the target repo ---
find_docs() {
  local docs=""
  [[ -f "${REPO_DIR}/CLAUDE.md" ]] && docs="${docs} CLAUDE.md"
  [[ -f "${REPO_DIR}/README.md" ]] && docs="${docs} README.md"
  [[ -f "${REPO_DIR}/CONTRIBUTING.md" ]] && docs="${docs} CONTRIBUTING.md"
  [[ -f "${REPO_DIR}/CHANGELOG.md" ]] && docs="${docs} CHANGELOG.md"
  echo "${docs}"
}

# --- Is this commit only priorities.md files? ---
# Seats commit their priorities.md many times a day, as
# `git -C <root> commit -m … -- priorities.md` with nothing staged, and the doc
# reminder never applies (#51). True when the commit names its paths after `--`
# and each one is a priorities.md. A pathspec commit takes exactly those paths,
# whatever the index holds, so the index isn't read. Quoted text (the messages)
# is cut out first, so a `--`, `;` or `&&` inside a message doesn't count. What
# this can't parse keeps the reminder: a heredoc message, a quoted path.
PATHSPEC_RE='git([[:space:]]+-C[[:space:]]+[^[:space:]]+)?[[:space:]]+commit[[:space:]]([^;&|]*[[:space:]])?--[[:space:]]+([^;&|]+)'
priorities_only() {
  local flat word
  local -a words
  [[ "${ORIGINAL}" == *"<<"* ]] && return 1
  flat="$(tr '\n' ' ' <<<"${ORIGINAL}" | sed -E -e 's/"([^"\\]|\\.)*"/Q/g' -e "s/'[^']*'/Q/g")"
  [[ "${flat}" =~ ${PATHSPEC_RE} ]] || return 1
  read -ra words <<<"${BASH_REMATCH[3]}"
  ((${#words[@]})) || return 1
  for word in "${words[@]}"; do
    [[ "${word##*/}" == "priorities.md" ]] || return 1
  done
}

# --- 1. `git commit` → block if any staged file is over GitHub's 100MB limit ---
# GitHub hard-rejects pushes containing files >100MB (no LFS configured).
# Pushing then having to amend / rewrite history is painful, so catch at
# commit time. Tolerant of edge cases (non-repo dir, missing files).
if [[ "${CMD_LINE}" =~ (^|[[:space:]]|&|\;)git([[:space:]]+-C[[:space:]]+[^[:space:]]+)?[[:space:]]+commit ]]; then
  # `git diff --cached` exits 129 (usage error) when REPO_DIR is not a work
  # tree, and `set -e` + pipefail turn that into an abort — killing the size
  # guard AND the nag below. Gate on rev-parse so a mis-resolved or non-repo
  # REPO_DIR degrades to "skip the guard" instead of "kill the hook".
  if git -C "${REPO_DIR}" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    LARGE_FILES=$(git -C "${REPO_DIR}" diff --cached --name-only --diff-filter=AM 2>/dev/null \
      | while IFS= read -r f; do
        [ -z "${f}" ] && continue
        [ -f "${REPO_DIR}/${f}" ] || continue
        sz=$(stat -c%s "${REPO_DIR}/${f}" 2>/dev/null || stat -f%z "${REPO_DIR}/${f}" 2>/dev/null || echo 0)
        if [ "${sz}" -gt 104857600 ]; then # 100 * 1024 * 1024
          printf '  %s (%s bytes)\n' "${f}" "${sz}"
        fi
      done)
    if [ -n "${LARGE_FILES}" ]; then
      MSG="🛑 Commit blocked: staged file(s) exceed GitHub's 100MB limit.\n${LARGE_FILES}\nUnstage them (git restore --staged <path>), move to a gitignored location, or set up git-lfs before re-attempting."
      jq -n --arg msg "${MSG}" '{
        hookSpecificOutput: {
          hookEventName: "PreToolUse",
          permissionDecision: "deny",
          permissionDecisionReason: $msg
        }
      }'
      exit 0
    fi
  fi

  DOCS=$(find_docs)
  if [[ -n "${DOCS}" ]]; then
    # Exit here, not fall through: the cd rewrite below never sees a commit in
    # a repo with docs, and it would mangle `cd d && git commit … && git log`.
    if priorities_only; then exit 0; fi
    MSG="📝 Before committing: review${DOCS} in ${REPO_DIR} and update if changes affect structure, scripts, deps, or interfaces. Stage any doc changes alongside the commit."
    # additionalContext, NOT permissionDecisionReason. A reason is rendered only
    # when the decision is "deny"/"block" — on "allow" it is never displayed, so
    # under skipAutoPermissionPrompt + auto mode this nag reached nobody at all.
    # Dropping the "allow" also restores normal permission checking: carrying the
    # message that way was auto-approving every git commit as a side effect.
    #
    # additionalContext reaches the MODEL only — it is never rendered in the
    # user's terminal. systemMessage is the user-visible channel, so the nag
    # carries both: the full instruction for the model, one terse line for the
    # human who wants evidence the gate is alive.
    jq -n --arg ctx "${MSG}" --arg msg "📝 Doc-update check: ${DOCS# } in ${REPO_DIR##*/}" '{
      hookSpecificOutput: {
        hookEventName: "PreToolUse",
        additionalContext: $ctx
      },
      systemMessage: $msg
    }'
    exit 0
  fi
fi

# --- 2. Compound rewrite: `cd <dir> && git <args>` → `git -C <dir> <args>` ---
# Only rewrites the exact single-cd-then-single-git shape. Anything more
# complex (multiple &&, pipes, subshells) falls through untouched.
if [[ "${ORIGINAL}" =~ ^[[:space:]]*cd[[:space:]]+([^[:space:]&\;|]+)[[:space:]]*\&\&[[:space:]]*git[[:space:]]+(.*)$ ]]; then
  DIR="$(strip_quotes "${BASH_REMATCH[1]}")"
  REST="${BASH_REMATCH[2]}"
  REWRITTEN="git -C ${DIR} ${REST}"
  jq -n --arg cmd "${REWRITTEN}" '{
    hookSpecificOutput: {
      hookEventName: "PreToolUse",
      permissionDecisionReason: "Rewrote `cd && git ...` to `git -C ...` to avoid compound-expression permission check"
    },
    updatedInput: { command: $cmd }
  }'
  exit 0
fi

# Fall through: let the normal permission system decide.
exit 0
