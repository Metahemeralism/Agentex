"""Run: python3 -m unittest discover -s skills/latex-submit/scripts -p test_check.py"""
import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from check import main


class CheckTest(unittest.TestCase):
    def test_runs_every_cheap_check_from_the_project_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'src').mkdir()
            (root / 'paper').mkdir()
            (root / 'src' / 'train.py').write_text('from torch.optim import AdamW\nopt = AdamW(m, lr=3e-4)\n')
            (root / 'paper' / 'main.tex').write_text(
                '\\documentclass{article}\n\\begin{document}\nWe use a learning rate of 0.001 (Section~\\ref{sec:nope}).\n'
                '\\end{document}\n')
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = main([str(root), '--main', str(root / 'paper' / 'main.tex')])
            text = out.getvalue()
            self.assertEqual(code, 1)
            self.assertIn('✗  refs', text)
            self.assertIn('sec:nope', text)
            self.assertRegex(text, r'✗  settings .*\n\s+MISMATCH')
            self.assertIn('-  numbers    skipped: numbers NOT checked', text)  # no results: never a green tick
            self.assertNotRegex(text, r'(?m)^\S\s+claims')                      # no ledger yet: not run
            self.assertIn('paper/main.tex:3', text)                             # settings point at the right line


if __name__ == '__main__':
    unittest.main()
