"""Run: python3 -m unittest discover skills/latex-results-sync/scripts"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from results import audit, build, main, make, status, table


class SyncTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / 'results').mkdir()
        (self.root / 'paper').mkdir()
        self.reg = self.root / 'paper' / 'results.tex'

    def tearDown(self):
        self.tmp.cleanup()

    def write_results(self, acc):
        (self.root / 'results' / 'resnet.json').write_text(json.dumps(
            {'cifar10': {'acc': acc, 'loss': 0.2871}, 'params': 11173962, 'name': 'ResNet_18', 'nan': float('nan')}))

    def test_build_audit_and_stale(self):
        self.write_results(0.8731)
        values, changed = build([self.root / 'results'], self.reg)
        self.assertEqual(values['resnet.cifar10.acc'], '0.8731')
        self.assertEqual(values['resnet.name'], 'ResNet\\_18')  # escaped for LaTeX
        self.assertNotIn('resnet.nan', values)
        self.assertEqual(changed, [])

        (self.root / 'paper' / 'main.tex').write_text(
            'Abstract: we reach 87.3\\% accuracy.\n'                      # hand-typed, will go stale
            'Table: \\num{\\res{resnet.cifar10.acc}} and loss 0.287.\n'  # second number hard-coded
            'Undefined \\res{resnet.cifar100.acc}; model has 11173962 params.\n'
            '\\includegraphics[width=0.873\\linewidth]{x}  % 87.3 in a comment\n')
        _, f = audit(self.root / 'paper')
        kinds = {(k, line, tok) for k, _, line, tok, _ in f}
        self.assertIn(('HARD-CODED', 1, '87.3'), kinds)      # 0.8731 shown as a percentage
        self.assertIn(('HARD-CODED', 2, '0.287'), kinds)
        self.assertIn(('HARD-CODED', 3, '11173962'), kinds)
        self.assertIn(('UNDEFINED', 3, 'resnet.cifar100.acc'), kinds)
        self.assertEqual(len(kinds), 4)                      # width=0.873 and the comment are ignored

        self.write_results(0.8694)                           # the rerun from the research example
        _, changed = build([self.root / 'results'], self.reg)
        self.assertEqual(changed, ['resnet.cifar10.acc'])
        _, f = audit(self.root / 'paper')
        stale = [msg for k, _, line, tok, msg in f if k == 'STALE']
        self.assertEqual(len(stale), 1)
        self.assertIn('OLD value of resnet.cifar10.acc', stale[0])
        self.assertIn('0.8694', stale[0])

        self.write_results(0.8702)                           # two reruns later 87.3 is still stale
        build([self.root / 'results'], self.reg)
        _, f = audit(self.root / 'paper')
        self.assertEqual(sum(k == 'STALE' for k, *_ in f), 1)

    def test_table(self):
        csv_path = self.root / 'results' / 'main.csv'
        csv_path.write_text('method,acc_mean,acc_std,loss\nBaseline,88.1,0.4,0.41\nOurs & co,91.3,0.3,0.29\n')
        out = self.root / 'paper' / 'tables' / 'main.tex'
        table(csv_path, out, decimals=1, bold_max={'acc'}, bold_min={'loss'}, pm=True)
        t = out.read_text()
        self.assertIn('method & acc & loss', t)
        self.assertIn('Ours \\& co & \\textbf{91.3 $\\pm$ 0.3} & \\textbf{0.3}', t)
        self.assertIn('Baseline & 88.1 $\\pm$ 0.4 & 0.4', t)
        self.assertIn('\\toprule', t)

    def test_provenance(self):
        script = self.root / 'plot.py'
        script.write_text("import sys; open('fig.txt','w').write(open('data.csv').read().upper())")
        (self.root / 'data.csv').write_text('a,b\n')
        manifest = self.root / 'agentex-artifacts.json'
        manifest.write_text(json.dumps({'outputs': {'fig.txt': {
            'cmd': f'"{sys.executable}" plot.py', 'inputs': ['plot.py', '*.csv']}}}))
        outputs = json.loads(manifest.read_text())['outputs']
        self.assertEqual(status(self.root, outputs)[0]['fig.txt'][0], 'missing')
        self.assertEqual(make(manifest)[0][1], 'built')
        self.assertEqual(status(self.root, outputs)[0]['fig.txt'][0], 'ok')
        (self.root / 'data.csv').write_text('a,b\n1,2\n')
        st, msg = status(self.root, outputs)[0]['fig.txt']
        self.assertEqual((st, msg), ('stale', 'changed inputs: data.csv'))
        make(manifest)
        (self.root / 'fig.txt').write_text('edited by hand')
        self.assertEqual(status(self.root, outputs)[0]['fig.txt'][0], 'modified')
        self.assertEqual(main(['stale', '--manifest', str(manifest)]), 1)
        st = json.loads((self.root / '.agentex' / 'status' / 'provenance.json').read_text())
        self.assertEqual((st['tool'], st['status'], st['counts']), ('provenance', 'fail', {'modified': 1}))

    def test_make_rebuilds_outputs_downstream_of_a_stale_one(self):
        # issue #1: a.txt <- data.csv, b.txt <- a.txt, c.txt <- b.txt; one `make` must refresh the whole chain
        (self.root / 'data.csv').write_text('x')
        py = f'"{sys.executable}" -c'
        chain = {'a.txt': ('data.csv', 'data.csv'), 'b.txt': ('a.txt', 'a.txt'), 'c.txt': ('b.txt', 'b.txt')}
        outputs = {o: {'cmd': f"{py} \"import sys; open('{o}','w').write(open('{src}').read()+'.')\"", 'inputs': [src]}
                   for o, (src, _) in chain.items()}
        manifest = self.root / 'agentex-artifacts.json'
        manifest.write_text(json.dumps({'outputs': outputs}))
        make(manifest)
        self.assertTrue(all(status(self.root, outputs)[0][o][0] == 'ok' for o in outputs))
        (self.root / 'data.csv').write_text('y')
        report = make(manifest)
        self.assertEqual([(o, st) for o, st, _ in report], [('a.txt', 'built'), ('b.txt', 'built'), ('c.txt', 'built')])
        self.assertEqual((self.root / 'c.txt').read_text(), 'y...')
        self.assertTrue(all(status(self.root, outputs)[0][o][0] == 'ok' for o in outputs))
        self.assertEqual(make(manifest), [])  # nothing left to do
        # a failing feeder skips what depends on it instead of building from its stale file
        (self.root / 'data.csv').write_text('z')
        outputs['a.txt']['cmd'] = f'{py} "raise SystemExit(1)"'
        manifest.write_text(json.dumps({'outputs': outputs}))
        self.assertEqual([(o, st) for o, st, _ in make(manifest)], [('a.txt', 'FAILED'), ('b.txt', 'SKIPPED'), ('c.txt', 'SKIPPED')])

    def test_make_records_runtime_and_gpu(self):
        fake = self.root / 'bin' / 'nvidia-smi'
        fake.parent.mkdir()
        fake.write_text('#!/bin/sh\necho "NVIDIA A100-SXM4-80GB, 81920 MiB"\n')
        fake.chmod(0o755)
        manifest = self.root / 'agentex-artifacts.json'
        manifest.write_text(json.dumps({'outputs': {'out.txt': {'cmd': 'echo hi > out.txt', 'inputs': []}}}))
        with mock.patch.dict(os.environ, {'PATH': f'{fake.parent}{os.pathsep}{os.environ["PATH"]}'}):
            make(manifest)
        rec = json.loads((self.root / '.agentex' / 'artifacts.lock.json').read_text())['out.txt']
        self.assertGreaterEqual(rec['seconds'], 0)
        self.assertEqual(rec['host']['gpus'], ['NVIDIA A100-SXM4-80GB, 81920 MiB'])
        self.assertEqual(rec['host']['cpus'], os.cpu_count())

    def test_audit_reads_scaled_numbers(self):
        self.write_results(0.8731)
        build([self.root / 'results'], self.reg)
        (self.root / 'paper' / 'main.tex').write_text(
            'The model has 11.2M parameters, i.e.\\ 11.17~million.\n'
            'At 300K and 64k tokens nothing matches; 10MB is a size.\n')
        _, f = audit(self.root / 'paper')
        got = {(line, tok): msg for k, _, line, tok, msg in f if k == 'HARD-CODED'}
        self.assertEqual(set(got), {(1, '11.2M'), (1, '11.17~million')})
        self.assertIn('\\fpeval{\\res{resnet.params}/1000000}}M', got[(1, '11.2M')])

    def test_audit_without_registry_uses_results_folder_and_git_history(self):
        git = lambda *a: subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@t', *a], cwd=self.root,
                                        capture_output=True, check=True)
        git('init', '-q')
        self.write_results(0.8731)
        git('add', '-A')
        git('commit', '-qm', 'first run')
        self.write_results(0.8691)                           # rerun, never built into a registry
        (self.root / 'paper' / 'main.tex').write_text('Abstract: 87.3\\% accuracy.\nTable: 86.9\\%.\n')
        src, f = audit(self.root / 'paper')
        self.assertEqual(src, (self.root / 'results').resolve())
        kinds = {(k, line, tok) for k, _, line, tok, _ in f}
        self.assertEqual(kinds, {('STALE', 1, '87.3'), ('HARD-CODED', 2, '86.9')})

        (self.root / 'results' / 'resnet.json').unlink()      # nothing to check against: never "ok"
        self.assertEqual(main(['audit', str(self.root / 'paper')]), 2)
        st = json.loads((self.root / '.agentex' / 'status' / 'numbers.json').read_text())
        self.assertEqual(st['status'], 'warn')

    def test_audit_writes_status(self):
        self.write_results(0.8731)
        build([self.root / 'results'], self.reg)
        (self.root / 'paper' / 'main.tex').write_text('We reach 87.3\\% and \\res{nope}.\n')
        self.assertEqual(main(['audit', str(self.root / 'paper')]), 1)
        st = json.loads((self.root / '.agentex' / 'status' / 'numbers.json').read_text())
        self.assertEqual((st['status'], st['counts']), ('fail', {'stale': 0, 'undefined': 1, 'hard-coded': 1}))
        self.assertEqual(st['items'][0]['where'], 'paper/main.tex:1')


if __name__ == '__main__':
    unittest.main()
