#!/usr/bin/env python3
"""AgenTeX's cheap offline checks in one deterministic run (what /agentex:check and the pane's `c` key do).

  check.py [project] [--main paper/main.tex]      project: the repo holding the code and the paper (default .)

Finds the main document, then runs the numbers audit, stale figures (when agentex-artifacts.json exists),
labels and citation keys, undisclosed settings (the whole project is the code folder), figures as printed,
and the claim and review-issue ledgers when they exist. Prints one line per check plus the first findings
of each, and exits 1 if any check has findings. Each check writes .agentex/status/<tool>.json for the
/agentex pane. Changes nothing. No network. Stdlib only.
"""
import argparse
import shutil
import subprocess
import sys
from pathlib import Path

SKILLS = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SKILLS / 'latex-review' / 'scripts'))
from issues import find_main  # noqa: E402

SLOW = ('Not run (slow or online): cite_verify.py (citations), cite_claims.py, repro.py smoke, html_check.py, '
        'related.py, overlap.py')


def checks(root, main):
    """-> (name, script under skills/, args, cwd) for every check that has something to look at."""
    paper = main.parent
    holder = lambda name: next((d for d in (root, paper) if (d / '.agentex' / name).exists()), None)
    yield 'numbers', 'latex-results-sync/scripts/results.py', ['audit', paper], root
    if (root / 'agentex-artifacts.json').exists():
        yield 'provenance', 'latex-results-sync/scripts/results.py', ['stale', '--paper', paper], root
    yield 'refs', 'latex-references/scripts/check_refs.py', [paper], root
    yield 'settings', 'latex-consistency/scripts/settings_audit.py', [root, paper], root
    tex = shutil.which('latexmk') or shutil.which('tectonic')
    yield 'figures', 'latex-tables-figures/scripts/figcheck.py', [main] + ([] if tex else ['--no-compile']), root
    if holder('claims.json'):
        yield 'claims', 'latex-consistency/scripts/claims.py', ['report'], holder('claims.json')
    if holder('issues.json'):
        yield 'issues', 'latex-review/scripts/issues.py', ['list', '--open'], holder('issues.json')


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('project', nargs='?', default='.', type=Path)
    ap.add_argument('--main', type=Path, help='the main .tex (default: the shallowest main document)')
    args = ap.parse_args(argv)
    root = args.project.resolve()
    main_tex = args.main or find_main(root)
    if not main_tex:
        print(f'no main document (\\documentclass + \\begin{{document}}) under {root}')
        return 2
    print(f'AgenTeX checks · {main_tex.resolve().relative_to(root) if root in main_tex.resolve().parents else main_tex}')
    found = False
    for name, script, script_args, cwd in checks(root, main_tex.resolve()):
        if not (SKILLS / script).exists():
            print(f'-  {name:10s} skipped: {script.split("/")[0]} is not installed')
            continue
        try:
            p = subprocess.run([sys.executable, str(SKILLS / script), *map(str, script_args)], cwd=str(cwd),
                               capture_output=True, text=True, timeout=300)
            rc, out = p.returncode, (p.stdout.strip() or p.stderr.strip())
        except subprocess.TimeoutExpired:
            rc, out = 1, 'timed out after 300s'
        lines = [line.rstrip() for line in out.splitlines() if line.strip()]
        if rc == 2:  # the script's "nothing to check yet": its first line says why
            print(f'-  {name:10s} skipped: {lines[0] if lines else "nothing to check"}')
            continue
        found |= rc != 0
        print(f'{"✓" if rc == 0 else "✗"}  {name:10s} {lines[-1] if lines else ""}')
        for line in lines[:-1][:6] if rc else []:
            print(f'     {line}')
    print(SLOW)
    return 1 if found else 0


if __name__ == '__main__':
    sys.exit(main())
