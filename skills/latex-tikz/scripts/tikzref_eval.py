#!/usr/bin/env python3
"""Does tikzref.py find the right prior art for what people actually ask for?

Usage: tikzref_eval.py [--split tune|holdout|all] [-k 3] [-v]
Each case is a request in the user's words (not TikZ vocabulary) and a check a correct example must
pass: the technique the user needs appears in its code. Reports hit@k (a correct example among the
top k) and MRR. Tune the INTENTS vocabulary and the ranking on `tune`; report `holdout` untouched.
"""
import argparse
import re
import sys

from tikzref import load, search


def has(*needles):
    """All needles (regexes) appear in the example's code."""
    return lambda r: all(re.search(n, r.get('c', ''), re.I) for n in needles)


def any_of(*checks):
    return lambda r: any(c(r) for c in checks)


TUNE = [
    ('a curly brace under part of the figure with a label', has(r'brace')),
    ('draw a box around a group of nodes', has(r'fit\s*=')),
    ('shaded rectangle behind some nodes to group them', has(r'background')),
    ('flowchart with a yes/no decision', has(r'diamond')),
    ('state machine with a start state and an accepting state', any_of(has(r'accepting'), has(r'initial'))),
    ('zoom in on part of a picture with a magnified inset', has(r'spy')),
    ('family tree or org chart hierarchy', has(r'child')),
    ('mark the angle between two lines', has(r'angle')),
    ('find the point where two curves cross', has(r'intersections')),
    ('a wavy squiggly line', any_of(has(r'snake'), has(r'zigzag'), has(r'coil'))),
    ('fill a region with diagonal hatching', has(r'pattern')),
    ('a shaded 3d looking ball', any_of(has(r'ball color'), has(r'shading'))),
    ('box with a drop shadow', has(r'shadow')),
    ('electrical circuit with a resistor', has(r'resistor')),
    ('petri net with tokens in places', any_of(has(r'tokens?'), has(r'petri'))),
    ('mind map of related concepts', has(r'mindmap')),
    ('label written along an arrow halfway', any_of(has(r'midway'), has(r'sloped'), has(r'pos\s*=\s*\.5'))),
    ('boxes with rounded corners', has(r'rounded corners')),
    ('venn diagram with overlapping transparent circles', any_of(has(r'opacity', r'circle'), has(r'even odd rule'))),
    ('draw a cube in 3d', any_of(has(r'canvas is'), has(r'3d view'), has(r'perspective'), has(r'x\s*=\s*\{?\(')),),
    ('plot the sine function', has(r'sin')),
    ('nodes arranged in rows and columns like a table', has(r'matrix')),
    ('repeat a shape many times', has(r'foreach')),
    ('fancy arrow heads', any_of(has(r'Stealth'), has(r'Latex\['), has(r'arrows\.meta'))),
    ('quickly draw a network of nodes and edges', has(r'\\graph')),
    ('automatic layout of a big tree', has(r'tree layout')),
    ('force directed network layout', has(r'spring')),
    ('calendar for a month', has(r'calendar')),
]

HOLDOUT = [
    ('paper net to fold into a 3d solid', has(r'folding|dodecahedron|cube')),
    ('make a node move in an animation', has(r'animate')),
    ('cut a picture to the shape of a circle', has(r'clip')),
    ('turn the text of a node sideways', has(r'rotate')),
    ('smooth curve through a few points', any_of(has(r'smooth'), has(r'controls'), has(r'out\s*='))),
    ('dashed lines', has(r'dashed')),
    ('place one box to the right of another', any_of(has(r'right\s*=\s*of'), has(r'right of'))),
    ('a sequence of boxes joined one after another', has(r'chain')),
    ('entity relationship diagram', any_of(has(r'entity'), has(r'attribute'))),
    ('scatter plot with dots', any_of(has(r'only marks'), has(r'mark\s*='), has(r'scatter'))),
    ('x and y axes with a grid', has(r'grid')),
    ('put a label above a point', any_of(has(r'label\s*='), has(r'above'))),
]


def evaluate(cases, k=3, verbose=False, records=None):
    records = records or load()
    hits, rr = 0, 0.0
    for query, ok in cases:
        found = search(records, query, n=10)
        rank = next((i for i, r in enumerate(found, 1) if ok(r)), None)
        hits += bool(rank and rank <= k)
        rr += 1 / rank if rank else 0
        if verbose and not (rank and rank <= k):
            top = '; '.join(f"{r['p']}: {r['s'][:40]}" for r in found[:3]) or 'nothing'
            print(f'MISS  {query!r} (rank {rank or ">10"})  top: {top}')
    return hits / len(cases), rr / len(cases)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--split', choices=['tune', 'holdout', 'all'], default='tune')
    ap.add_argument('-k', type=int, default=3)
    ap.add_argument('-v', action='store_true', help='list the misses')
    args = ap.parse_args(argv)
    cases = {'tune': TUNE, 'holdout': HOLDOUT, 'all': TUNE + HOLDOUT}[args.split]
    hit, mrr = evaluate(cases, args.k, args.v)
    print(f'{args.split}: {len(cases)} requests · hit@{args.k} {hit:.0%} · MRR {mrr:.2f}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
