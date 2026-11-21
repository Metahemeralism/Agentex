---
description: Run AgenTeX's cheap offline checks on this paper (numbers, stale figures, references, settings, claims, figures, open issues)
---
Run AgenTeX's quick offline checks on the LaTeX paper in this project with one command, from the project root (the repo that holds the code and the paper): `python3 <latex-submit>/scripts/check.py`. It is in the latex-submit skill's `scripts/` folder; load that skill to get its path. Pass `--main <file.tex>` only if it picks the wrong main document. Do not run the checks one by one: `check.py` finds the paper and the code itself, skips what has nothing to check yet, and writes the results the `/agentex` pane shows.

Change nothing in the paper. Then report:

1. A short table: check, ✓/✗/skipped, the top finding as `file:line`.
2. The one fix to make first. A STALE number or a MISMATCH setting comes before anything else, because it is a wrong statement in the paper. For an UNDISCLOSED setting, ask whether it matters for reproducing the results rather than calling it an error.
3. If numbers were checked straight against `results/` (no registry yet), offer to set up `\res{}` macros (latex-results-sync) so the numbers update themselves after the next rerun.
4. Name the slow or online checks it lists as optional next steps. Put citation verification first if `.agentex/cite-cache.json` does not exist yet.
