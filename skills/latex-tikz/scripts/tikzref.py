#!/usr/bin/env python3
"""Find official PGF/TikZ manual examples (prior art) for what you want to draw, offline.

Usage:
  tikzref.py "box around a group of nodes"     # top 3 examples, plain-language requests are fine
  tikzref.py brace decoration -n 5
  tikzref.py "spring layout" -l gd             # only pages whose name contains "gd"
  tikzref.py --keys chains join                # option/command signatures for a library
  tikzref.py --list                            # pages and counts

Ranking: BM25 over the code, the manual section and the sentence that introduces the example, with
plain-language requests ("venn diagram", "zoomed inset") mapped to the manual's vocabulary (INTENTS).
At most one example per manual section, so the top results show different techniques.
Each result says what it shows, which libraries it needs and links to its rendered picture.
Source: https://tikz.dev (PGF/TikZ manual, LPPL 1.3c; see ../reference/NOTICE.md).
"""
import argparse
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path

INDEX = Path(__file__).resolve().parent.parent / 'reference' / 'tikz-manual.jsonl'
SITE = 'https://tikz.dev/'
K1, B = 1.2, 0.75
HEAD_WEIGHT = 2.0      # a word in the section title or description counts double a word in the code
EXPANSION_WEIGHT = 0.7  # manual vocabulary added for a plain-language request counts a little less
STOP = set('a an the of to and or in on for with by at from into as is are be it its this that some any my me i '
           'we you want need how make draw drawing picture figure diagram tikz show using use like one two few them these those'.split())

# What people call a figure or effect -> the words the manual uses for the technique.
# Keys match at word starts in the request ("magnif" matches "magnified"). Keep entries general:
# tune them against tikzref_eval.py's `tune` split, never its `holdout` split.
INTENTS = {
    # layout, grouping, placement
    'group': ['fit', 'background'], 'box around': ['fit'], 'surround': ['fit'], 'enclos': ['fit'],
    'behind': ['on background layer'], 'background': ['on background layer'],
    'next to': ['right=of', 'positioning'], 'beside': ['right=of', 'positioning'],
    'to the right': ['right=of', 'positioning'], 'below': ['below=of', 'positioning'], 'above': ['above', 'label'],
    'rows and columns': ['matrix of nodes'], 'table': ['matrix of nodes'], 'grid of': ['matrix of nodes'],
    'sequence': ['chain', 'on chain'], 'one after another': ['chain', 'join'], 'pipeline': ['chain', 'join'],
    # diagram types
    'flowchart': ['diamond', 'chain', 'positioning'], 'decision': ['diamond'],
    'state machine': ['automata', 'state', 'initial', 'accepting'], 'automat': ['automata', 'state'],
    'finite state': ['automata', 'state'], 'markov': ['automata', 'state', 'loop'],
    'family tree': ['child', 'tree'], 'org chart': ['child', 'tree'], 'hierarch': ['child', 'level distance'],
    'mind map': ['mindmap', 'concept'], 'mindmap': ['mindmap', 'concept'],
    'petri': ['petri', 'place', 'transition', 'tokens'], 'token': ['tokens'],
    'circuit': ['circuit ee', 'resistor'], 'resistor': ['resistor'], 'capacitor': ['capacitor'],
    'entity': ['entity', 'attribute', 'relationship'], 'er diagram': ['entity', 'attribute', 'relationship'],
    'network': ['graph'], 'nodes and edges': ['graph'], 'graph': ['graph'],
    'automatic layout': ['layout', 'graphdrawing'], 'big tree': ['tree layout'], 'large tree': ['tree layout'],
    'force directed': ['spring layout'], 'force-directed': ['spring layout'], 'layered': ['layered layout'],
    'phylogen': ['phylogenetic tree layout'], 'circular layout': ['simple necklace layout'],
    'calendar': ['calendar'], 'month': ['calendar'], 'venn': ['circle', 'fill opacity'],
    # annotations
    'brace': ['brace', 'decoration'], 'curly': ['brace'], 'angle': ['angles', 'pic', 'angle'],
    'along': ['midway', 'sloped', 'pos'], 'halfway': ['midway', 'pos'], 'middle of': ['midway'],
    'label': ['label', 'above'], 'annotat': ['pin', 'label'], 'callout': ['pin', 'callout'],
    # geometry and paths
    'cross': ['intersections', 'name path'], 'intersect': ['intersections', 'name path'],
    'curve': ['controls', 'out', 'in', 'smooth'], 'smooth': ['smooth', 'plot'], 'bezier': ['controls'],
    'arc': ['arc'], 'circle': ['circle'], 'polar': ['polar'], 'spiral': ['polar', 'plot'],
    'sine': ['sin', 'plot', 'domain'], 'function': ['plot', 'domain'], 'plot': ['plot'],
    'axes': ['axis', 'grid'], 'axis': ['axis'], 'grid': ['grid'], 'coordinate system': ['axis', 'grid'],
    'scatter': ['only marks', 'mark'], 'dots': ['mark'], 'bar': ['ycomb', 'bar'],
    'repeat': ['foreach'], 'many times': ['foreach'], 'loop': ['foreach'], 'copies': ['foreach'],
    'cube': ['canvas is', '3d', 'perspective'], '3d': ['canvas is', '3d', 'perspective'],
    'perspective': ['perspective', '3d view'], 'isometric': ['3d', 'canvas is'],
    'fold': ['folding'], 'paper net': ['folding'],
    # style and effects
    'wavy': ['snake', 'decorate'], 'squiggl': ['snake', 'coil', 'decorate'], 'zigzag': ['zigzag', 'decorate'],
    'hatch': ['pattern', 'north east lines'], 'stripe': ['pattern'], 'dotted fill': ['pattern'],
    'gradient': ['shading', 'left color'], 'shaded': ['fill'], 'sphere': ['ball color'],  # a "shaded box" is a filled one
    'ball': ['ball color'], 'shadow': ['drop shadow', 'shadows'],
    'transparen': ['opacity', 'transparency group'], 'overlap': ['opacity'], 'see-through': ['opacity'],
    'rounded': ['rounded corners'], 'dashed': ['dashed'], 'dotted': ['dotted'], 'thick': ['thick', 'line width'],
    'arrow head': ['arrows.meta', 'stealth', 'latex'], 'arrowhead': ['arrows.meta', 'stealth', 'latex'],
    'arrow tip': ['arrows.meta', 'stealth', 'latex'],
    'zoom': ['spy', 'magnification'], 'magnif': ['spy', 'magnification'], 'inset': ['spy'],
    'clip': ['clip'], 'crop': ['clip'], 'cut': ['clip'], 'mask': ['clip'],
    'rotat': ['rotate'], 'sideways': ['rotate'], 'turn': ['rotate'], 'mirror': ['xscale=-1'],
    'animat': ['animate'], 'move': ['animate'],
}


def load():
    with INDEX.open(encoding='utf-8') as fh:
        return [json.loads(line) for line in fh]


def stem(w):
    for suf in ('ing', 'ed', 'es', 's'):
        if len(w) > len(suf) + 3 and w.endswith(suf):
            return w[:-len(suf)]
    return w


def tokens(text):
    return [stem(w) for w in re.split(r'[^a-z0-9]+', text.lower()) if w and w not in STOP]


def terms_of(query):
    """[(term, weight)] for a request, plus [phrase] the manual vocabulary adds (scored as exact phrases)."""
    q = query.lower()
    terms = Counter({t: 1.0 for t in tokens(q)})
    phrases = []
    for key, adds in INTENTS.items():
        if re.search(r'(?<![a-z0-9])' + re.escape(key), q):
            for phrase in adds:
                phrases.append(phrase)
                for t in tokens(phrase):
                    terms[t] = max(terms[t], EXPANSION_WEIGHT)
    return list(terms.items()), list(dict.fromkeys(phrases))


class Index:
    """BM25 over head (page, section, description, libraries) and body (code or signature)."""

    def __init__(self, records):
        self.records = records
        self.docs = []
        df = Counter()
        for r in records:
            head = Counter(tokens(' '.join([r['p'].replace('-', ' '), r['s'], r.get('d', ''), ' '.join(r.get('l', []))])))
            body = Counter(tokens(r.get('c') or r.get('k', '')))
            tf = Counter({t: body[t] + HEAD_WEIGHT * head[t] for t in body.keys() | head.keys()})
            self.docs.append((tf, sum(tf.values())))
            df.update(tf.keys())
        n = max(1, len(records))
        self.avg = sum(length for _, length in self.docs) / n
        self.idf = {t: math.log(1 + (n - d + 0.5) / (d + 0.5)) for t, d in df.items()}

    def score(self, i, terms, phrases):
        tf, length = self.docs[i]
        s = 0.0
        for t, w in terms:
            f = tf.get(t)
            if f:
                s += w * self.idf[t] * f * (K1 + 1) / (f + K1 * (1 - B + B * length / self.avg))
        if s and phrases:
            text = ' '.join((self.records[i].get('c') or self.records[i].get('k', '')).lower().split())
            s += sum(1.0 for p in phrases if ' ' in p and p in text)  # multiword keys like "ball color"
        return s


_CACHE = {}


def search(records, query, n=3, lib=None, keys=False):
    """Best n records for `query`: examples (or, with keys=True, signatures), one per manual section."""
    idx = _CACHE.get(id(records))
    if idx is None:
        idx = _CACHE[id(records)] = Index(records)
    terms, phrases = terms_of(query)
    if not terms:
        return []
    scored = []
    for i, r in enumerate(records):
        if ('k' in r) != keys or (lib and lib not in r['p']):
            continue
        s = idx.score(i, terms, phrases)
        if s > 0:
            scored.append((s - len(r.get('c') or r.get('k', '')) / 4000, i))  # shorter reads cheaper on ties
    scored.sort(reverse=True)
    out, sections = [], set()
    for _, i in scored:
        r = records[i]
        if not keys and (r['p'], r['s']) in sections:
            continue
        sections.add((r['p'], r['s']))
        out.append(r)
        if len(out) == n:
            break
    return out


def show(r):
    link = SITE + r['p'] + (f"#{r['a']}" if r.get('a') else '')
    lines = [f"% --- {r['s']}  ({link})"]
    if r.get('d'):
        lines.append(f"% shows: {r['d']}")
    meta = [f"needs \\usetikzlibrary{{{','.join(r['l'])}}}"] if r.get('l') else []
    if r.get('i'):
        meta.append(f"picture: {SITE}pgfmanual-images/{r['i']}")
    if meta:
        lines.append('% ' + ' · '.join(meta))
    return '\n'.join(lines + [r['c'], ''])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('query', nargs='*')
    ap.add_argument('-n', type=int, default=3, help='number of results (default 3)')
    ap.add_argument('-l', '--lib', help='only pages whose name contains this, e.g. trees, shapes, gd, tutorial')
    ap.add_argument('--keys', metavar='LIB', help='list option/command signatures for a library page')
    ap.add_argument('--list', action='store_true', help='list indexed pages')
    args = ap.parse_args(argv)
    records = load()

    if args.list:
        for page, cnt in sorted(Counter(r['p'] for r in records if 'c' in r).items()):
            print(f'{page:28s} {cnt:4d} examples')
        return 0
    if args.keys:
        rows = [r for r in records if 'k' in r and args.keys in r['p']]
        if args.query:
            rows = search(rows, ' '.join(args.query), n=args.n, keys=True)
        for r in rows:
            print(f"{r['k']}    [{r['s']}]")
        return 0 if rows else 1
    if not args.query:
        ap.print_help()
        return 2

    hits = search(records, ' '.join(args.query), n=args.n, lib=args.lib)
    print('\n'.join(show(r) for r in hits), end='')
    if not hits:
        print('no match; try other words, a library name (-l), or --list', file=sys.stderr)
    return 0 if hits else 1


if __name__ == '__main__':
    sys.exit(main())
