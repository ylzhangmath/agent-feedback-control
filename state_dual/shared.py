"""Paths and deterministic I/O, without model state."""
import csv
import gzip
import hashlib
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent
DATA = ROOT / 'data'
OUT = ROOT / 'results'
PREV = REPO / 'state_semantics'


def dump(x):
    return json.dumps(x, sort_keys=True, ensure_ascii=False, separators=(',', ':'))


def sig(x):
    return hashlib.sha256(dump(x).encode()).hexdigest()[:16]


def save(name, rows):
    DATA.mkdir(exist_ok=True, parents=True)
    with gzip.GzipFile(str(DATA/(name+'.jsonl.gz')), 'wb', mtime=0) as out:
        for row in rows:
            out.write((dump(row)+'\n').encode())


def read(name, folder=None):
    with gzip.open((folder or DATA)/(name+'.jsonl.gz'), 'rt') as f:
        yield from map(json.loads, f)


def table(name, rows):
    OUT.mkdir(exist_ok=True, parents=True)
    rows = list(rows)
    with (OUT/(name+'.csv')).open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=rows[0], lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def groups(rows, key):
    g = defaultdict(list)
    for r in rows:
        g[r[key]].append(r)
    return sorted(g.items())


def fraction(a, b):
    return round(float(a/b), 6) if b else ''
