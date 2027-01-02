---
name: improve
description: Fixes the market tasks using the problems they logged. Finds what keeps going wrong in past emails, fixes the cause and tests it. Use when the user wants to fix, improve or review the market tasks.
license: MIT
allowed-tools: Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/*)
---

# Fix what keeps going wrong

1. Gather past emails as "Looking back" in `${CLAUDE_PLUGIN_ROOT}/guides/data.md` describes, then run `history.py digest 30`.
2. Start with anything the user complained about. Rank the rest by how often it came back and how much it hurt the email.
3. Run the failing command yourself to find the cause. It could be a broken source, a bad instruction, something missing, or a run that never started.
4. Fix the top few. Anything personal goes into the settings, `my-rules.md` or the user's own strategies. Anything that affects everybody goes into the plugin: change it, run `python3 -m unittest discover tests`, and offer a pull request. Keep personal data, holdings and stock calls out of the repository.
5. Run the command again and show that it works. Say what is still broken and what only the user can fix.
