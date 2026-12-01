---
name: block-wide-regex-window
enabled: true
event: bash
action: block
conditions:
  - field: command
    operator: regex_match
    pattern: (?<!git )\b[eu]?grep\b(?!.*\s(?:-[a-z]*p|--perl))(?:.*\\?\{\d*,0*(?:1[6-9]|[2-9]\d|[1-9]\d\d+)\\?\}){2}
---

**Blocked: ugrep can't compile this pattern.**

Claude Code's `grep` is ugrep, and it rejects a pattern with a window on both sides of the match (`.{0,N}X.{0,N}`, N of 16 or more) as "exceeds complexity limits", whatever the file size. Use one of these instead:

- the same pattern with `grep -P` (PCRE) or `rg -o`: both take any width;
- a window on one side only, such as `X.{0,400}`;
- for a `.jsonl` transcript, `jq` on the field you need.
