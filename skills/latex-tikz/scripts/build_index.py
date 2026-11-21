#!/usr/bin/env python3
"""Rebuild reference/tikz-manual.jsonl from the HTML PGF/TikZ manual at https://tikz.dev.

Maintainer tool, not needed at runtime. Usage: python3 build_index.py [--cache DIR]
Crawls every manual page linked from the site (tutorials, TikZ, libraries, graph drawing, data
visualization, basic layer, utilities), politely: one request a second, cached, identified.
Each output line is one record:
  {"p": page, "s": section, "a": anchor, "c": code, "d": what the example shows, "i": rendered svg, "l": [libraries]}
  {"p": page, "s": section, "k": key/command signature}
Content is LPPL 1.3c, see reference/NOTICE.md.
"""
import argparse
import html
import json
import re
import time
import urllib.request
from pathlib import Path

SITE = 'https://tikz.dev/'
AGENT = 'AgenTeX-index-builder (https://github.com/Metahemeralism/Agentex)'
SKIP_PAGES = {'install', 'license', 'index-of-macros'}  # no examples worth indexing
LINK = re.compile(r'href="/?([A-Za-z0-9_-]+)(?:#[^"]*)?"')
ITEM = re.compile(
    r'<h[2-6][^>]*>(?P<h>.*?)</h[2-6]>'
    r'|<figure class="example">(?P<fig>.*?)</figure>'
    r'|<p>(?P<para>.*?)</p>'
    r'|<(?:dt|div) class="entryheadline">(?P<k>.*?)</(?:dt|div)>', re.S)
ANCHOR = re.compile(r'class="sectionnumber" id="([^"]+)"')
LIBS = re.compile(r'\\use(?:tikz|gd|pgf)library\s*(?:\[[^\]]*\])?\s*\{([^}]*)\}')
DESC_LEN = 240


def plain(fragment):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', '', fragment))).replace('¶', '').strip()


def code(fragment):
    s = re.sub(r'<button[^>]*>.*?</button>|<!--.*?-->', '', fragment, flags=re.S)
    s = re.sub(r'<br\s*/?>\s*', '\x00', s)       # the only real line breaks
    s = re.sub(r'\s*\n\s*', ' ', s)               # prettier-wrapped HTML: newline == one space
    s = re.sub(r'<[^>]+>', '', s).replace('\x00', '\n')
    return html.unescape(s).replace('\xa0', ' ').strip()


def records(page, text):
    section, anchor, para = '', '', ''
    for m in ITEM.finditer(text):
        if m['h'] is not None:
            section, para = plain(m['h']), ''
            a = ANCHOR.search(m['h'])
            anchor = a[1] if a else anchor
        elif m['para'] is not None:
            para = plain(m['para']) or para
        elif m['fig'] is not None:
            c = re.search(r'<div class="example-code">(.*?)</div>', m['fig'], re.S)
            if not c:
                continue
            body = code(c[1])
            rec = {'p': page, 's': section, 'a': anchor, 'c': body}
            if para:
                rec['d'] = para if len(para) <= DESC_LEN else para[:DESC_LEN - 1].rsplit(' ', 1)[0] + '…'
            img = re.search(r'src="(pgfmanual-images/[^"]+)"', m['fig'])
            if img:
                rec['i'] = img[1].split('/')[-1]
            libs = sorted({x.strip() for g in LIBS.findall(body) for x in g.split(',') if x.strip()})
            if libs:
                rec['l'] = libs
            yield rec
        else:
            yield {'p': page, 's': section, 'k': plain(m['k'])}


def fetch(page, cache):
    f = cache / f'{page or "index"}.html'
    if not f.exists():
        req = urllib.request.Request(SITE + page, headers={'User-Agent': AGENT})
        f.write_bytes(urllib.request.urlopen(req, timeout=30).read())
        time.sleep(1.0)  # be polite to a volunteer-run site
    return f.read_text(encoding='utf-8', errors='replace')


def crawl(cache):
    """Every page reachable from the front page, in discovery order."""
    order, queue, seen = [], [''], {''}
    while queue:
        page = queue.pop(0)
        try:
            text = fetch(page, cache)
        except OSError as e:  # a dead link must not stop the build
            print(f'skip {page}: {e}')
            continue
        if page:
            order.append(page)
        for slug in LINK.findall(text):
            if slug not in seen and slug not in SKIP_PAGES and not slug.startswith('pgfmanual'):
                seen.add(slug)
                queue.append(slug)
    return order


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cache', type=Path, default=Path('.tikzdev-cache'))
    args = ap.parse_args()
    args.cache.mkdir(exist_ok=True)
    out = Path(__file__).resolve().parent.parent / 'reference' / 'tikz-manual.jsonl'
    seen, n, pages = set(), 0, crawl(args.cache)
    with out.open('w', encoding='utf-8') as fh:
        for page in pages:
            for r in records(page, fetch(page, args.cache)):
                key = r.get('c') or r['p'] + r['k']
                if key in seen:
                    continue
                seen.add(key)
                fh.write(json.dumps(r, ensure_ascii=False, separators=(',', ':')) + '\n')
                n += 1
    print(f'{n} records from {len(pages)} pages -> {out}')


if __name__ == '__main__':
    main()
