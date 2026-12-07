# CLAUDE.md

See `README.md` for directory structure, plugins, skills, and status line reference.
See `rules/` for development conventions (python, bash, skill, authoring, safety).

## Design Principles

Apply to all artifacts (CLAUDE.md, plans, memories, prose, code). Eric overthinks — push back on premature elaboration.

- **DOTS** (Don't Over-Think Shit) — default to MVP; extend only on clear need.
- **KISS** (Keep It Simple, Stupid) — audience has limited attention.

When auditing: keep (rare), extract to `rules/` (sometimes), delete (often). Net page count must go DOWN, not rearrange.

## Seat Roles

A seat declares its role in its project CLAUDE.md with a `**Seat role:**` line. Org docs live in `~/.claude/org/` (private repo, cloned by `bootstrap.sh`); roster + routing: `~/.claude/org/responsibilities.md`.

- **PL** (`**Seat role:** PL <slug>`) — directs, reviews, merges; never implements. Read `~/.claude/org/pl.md` + `~/.claude/org/workflow.md`.
- **Coordinator** (`**Seat role:** coordinator`) — Eric's cross-PL seat (`~/projects`); routes work to PLs.
- **Paper** (`**Seat role:** paper`) — a paper repo. Prose is usually driven by the owning PL, sometimes by Eric directly; either way, write directly — no issue/PR engineer workflow.
- **Engineer** — cwd is a git repo with no `Seat role` declared, or a non-git project dir that a PL sent a request to. Read and follow `~/.claude/org/engineer.md` before starting work.

## Eric's Time

When Eric says he spent time on something ("today I spent 2 hours on Y"), log it: `uv run ~/.claude/skills/planning/skills/good-night/scripts/log_time.py --hours 2 "Y"`. Add `--date YYYY-MM-DD` for another day, and `--tag "<owners> / research|report|other"` only when you know the project; otherwise it's labelled at the weekly review. On a host without the ledger it refuses and prints a ready dispatch to the coordinator: send that.

## Eric's TODOs

A TODO or a dated follow-up for Eric goes on his Obsidian board as a card (`/todo`, with the date on the card), never in Apple Reminders. Creating reminders is denied in settings (Eric, 12/1).

## Commit Workflow

`git commit` is allowed; `git_gate.sh` hook nags about doc updates — see `hooks/commit_guidelines.md`. Prefer `git -C <dir>` over `cd <dir> && git ...`.

- `git add` a new file before `git commit -- <path>`; an untracked path fails the pathspec.
- Signing refused → run `git config --show-origin --get user.signingkey`, leave the work staged, and tell Eric once, naming the file the key comes from. Don't unset it yourself.

## Safety Rules (Hook-Enforced)

- `rm` is blocked outside temp directories (`/tmp/`, scratchpad, project temp) -- use `trash`
- `git push --force` is blocked -- use `--force-with-lease`
- In `~/.config/lnk` (a live tree), `gh pr checkout` and `git checkout|switch|stash|reset` are blocked -- use a scratch clone or `git worktree`
- `git clean`, `git reset --hard`, `git checkout .` trigger warnings -- consider `git stash` first

## Tool Preferences

- Read over cat/head/tail/sed — for large files, Read with offset/limit
- Edit over sed/awk
- Write over echo/cat heredoc
- Never parallel Bash calls in one message (cascade failure) -- use TaskCreate
- A read that fails with "Resource deadlock avoided" means the file is cloud-only (OneDrive, Google Drive): run `hydrate <path>` (macOS) instead of retrying
- Never a bare `open <file|url>`: Eric's default handler is OpenIn, a picker that closes unless he clicks (and it mangled an OAuth URL). Name the app: PDF `open -a Preview`, Markdown `open -a Lettera`, websites `open -a Safari` except Google and work sites (Box, RakuRaku, other HRI-JP systems) `open -a "Google Chrome"`, anything else `open -a <its app>`. `open -R` (reveal in Finder) is fine
- Files Eric needs to send somewhere, or asks to put on Dropover: `open -a Dropover <file> [<file>...]` puts them on a new Dropover shelf on his screen (Eric, 12/7). Never use Dropover's cloud upload unless he asks: it publishes the files

## Script Invocation

- Always use `~/` home-relative paths, never relative; never `python`/`python3` directly
- Python: `uv run ~/path/script.py args`
- Bash: `bash ~/path/script.sh args`
