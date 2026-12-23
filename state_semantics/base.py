"""Small, non-text representations of publicly released task traces."""
import collections
import csv
import gzip
import hashlib
import json
import re
from pathlib import Path

BASE = Path(__file__).resolve().parent
DATA = BASE / 'data'
OUT = BASE / 'results'
APB = 'cd81f326aece8b0a3f6359e20df370690d3a98bf'
AGENCY = 'ea9008235da1864d00380f56e48c18270e84518c'
SHA = dict(hotpotqa='160eef2ded872d8dc6ddf4cee5752295fda691b6a9e99b5bafc2d484e6309c57',
           tau2='6f22818ff88822512767fe735f56e7b78bed4b9aaf26959144feb92f127e1e95',
           v2='7c3a1b4403d6f84495dc4344d9b5d5ba3865692654e1bad28ff6c5ad606b038f',
           gaia_dev='f7b75c668fc1e6ad943e8f6d93a21a9a8f5f076841e1230e1ed2fc6d05ce8192',
           bfcl='6aee0b71eff7feb872c6b54d962f8831b56f7bebf770cba9cb657f219afb6fe5')


def load(path, k):
    p = path / (k+'.jsonl')
    assert hashlib.sha256(p.read_bytes()).hexdigest() == SHA[k]
    with p.open() as f:
        yield from map(json.loads, f)


def compact(x):
    return json.dumps(x, sort_keys=True, separators=(',', ':'), ensure_ascii=False)


def identifier(x):
    return hashlib.sha256(compact(x).encode()).hexdigest()[:16]


def save(key, rows):
    DATA.mkdir(exist_ok=True)
    with gzip.GzipFile(str(DATA/(key+'.jsonl.gz')), 'wb', mtime=0) as f:
        for row in rows:
            f.write((compact(row)+'\n').encode())


def read(key):
    with gzip.open(DATA/(key+'.jsonl.gz'), 'rt') as f:
        return list(map(json.loads, f))


def write(key, rows):
    OUT.mkdir(exist_ok=True)
    rows = list(rows)
    with (OUT/(key+'.csv')).open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys(), lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def by(rows, key):
    groups = collections.defaultdict(list)
    for r in rows:
        groups[r[key]].append(r)
    return sorted(groups.items())


def rate(a, b):
    return round(float(a)/b, 6) if b else ''
