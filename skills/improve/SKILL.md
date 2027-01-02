---
name: improve
description: Fix the tasks using the faults they logged: find repeated problems across past emails, fix the cause, test and report. Use when the user says to fix, improve or review the market tasks.
---

# Improve the tasks from their own fault log
1. Look back: gather past emails as `guides/email.md` and the task skills describe, then `python3 scripts/history.py digest 30`.
2. Rank problems by how often they came back and what they cost the reader. Read the reader's own complaints first.
3. Find the cause by running the failing command. Separate a broken source, a wrong instruction, a missing feature, and a run that never started.
4. Fix the top few. Personal changes go in the config, `my-rules.md` or the user's own strategies. General ones go in the plugin: change the code or guide, run `python3 -m unittest discover tests`, and offer a pull request. Never put personal data, holdings or stock calls in the repository.
5. Run the affected command again and show that it now works. Say what is still broken and what only the user can fix.
