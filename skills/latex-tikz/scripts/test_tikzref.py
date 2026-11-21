"""Run: python3 -m unittest discover skills/latex-tikz/scripts"""
import unittest

import tikzref_eval
from tikzref import load, search, show, terms_of


class TikzrefTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records = load()

    def test_index_shape(self):
        examples = [r for r in self.records if 'c' in r]
        self.assertGreater(len(examples), 2500)
        self.assertTrue(all(r['p'] and ('c' in r) != ('k' in r) for r in self.records))
        self.assertGreater(sum('d' in r for r in examples) / len(examples), 0.95)  # what each example shows
        self.assertTrue(all(isinstance(r.get('l', []), list) for r in examples))
        pages = {r['p'] for r in examples}
        self.assertTrue({'tutorial', 'gd-trees', 'library-calender', 'tikz-animations'} <= pages)

    def test_relevant_hits(self):
        hit = search(self.records, 'brace decoration', n=1)[0]
        self.assertIn('decoration=brace', hit['c'].replace(' ', '').replace('{', '').replace('}', ''))
        self.assertTrue(all('fit' in r['c'] for r in search(self.records, 'fit', n=3, lib='library-fit')))
        keys = search([r for r in self.records if 'chains' in r['p']], 'join', n=5, keys=True)
        self.assertTrue(any(k['k'].startswith('/tikz/join') for k in keys))

    def test_plain_language_and_variety(self):
        terms, phrases = terms_of('a venn diagram')
        self.assertIn('opacity', dict(terms))
        self.assertIn('fill opacity', phrases)
        hits = search(self.records, 'tree', n=5)
        self.assertEqual(len({(r['p'], r['s']) for r in hits}), len(hits))  # one per manual section
        self.assertEqual(search(self.records, 'zzqxvw'), [])
        self.assertEqual(search(self.records, 'the of a'), [])  # stopwords only

    def test_show(self):
        r = {'p': 'library-spy', 's': '68 Spy Library', 'a': 'sec-68', 'd': 'Magnify part of a picture.',
             'i': 'image-9.svg', 'l': ['spy'], 'c': '\\begin{tikzpicture}\\end{tikzpicture}'}
        out = show(r)
        self.assertIn('https://tikz.dev/library-spy#sec-68', out)
        self.assertIn('% shows: Magnify part of a picture.', out)
        self.assertIn('needs \\usetikzlibrary{spy} · picture: https://tikz.dev/pgfmanual-images/image-9.svg', out)

    def test_finds_prior_art_for_real_requests(self):
        # Regression gate for the ranking and INTENTS: tuned on `tune`, `holdout` never tuned on.
        tune_hit, _ = tikzref_eval.evaluate(tikzref_eval.TUNE, records=self.records)
        all_hit, _ = tikzref_eval.evaluate(tikzref_eval.TUNE + tikzref_eval.HOLDOUT, records=self.records)
        self.assertGreaterEqual(tune_hit, 0.95)
        self.assertGreaterEqual(all_hit, 0.9)


if __name__ == '__main__':
    unittest.main()
