"""Read only the public messages needed by the observer. Do not expose target labels here."""
from pathlib import Path
import sys
import csv
import json
import hashlib
import gzip
from collections import defaultdict

ROOT=Path(__file__).resolve().parent
REPO=ROOT.parent
DATA=ROOT/'data'
OUT=ROOT/'results'
sys.path[:0]=[str(REPO/'state_dual'),str(REPO/'state_semantics')]
import observe
import collect
import base
import lexicon
import objects
import shared
import evaluate as dual
del sys.path[:2]
pack=shared.dump
key=shared.sig
groups=shared.groups
frac=shared.fraction


def save(name,rows):
    DATA.mkdir(parents=True,exist_ok=True)
    with gzip.GzipFile(str(DATA/(name+'.jsonl.gz')),'wb',mtime=0) as out:
        for row in rows:
            out.write((pack(row)+'\n').encode())


def read(name):
    return shared.read(name,DATA)


def table(name,rows):
    OUT.mkdir(parents=True,exist_ok=True)
    rows=list(rows)
    with (OUT/(name+'.csv')).open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=rows[0],lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def source(folder):
    for kind in observe.KINDS:
        for i,r in enumerate(base.load(folder,kind)):
            msgs=r['messages']
            n=sum(m['role']=='assistant' for m in msgs)
            if n>=10:
                domain=r['data_source'] if kind=='tau2' else 'bfcl' if kind=='bfcl' else 'research'
                yield kind+'-'+str(i),domain,n,msgs


def stream(messages,single):
    goals=[]
    pos=0
    for i,m in enumerate(messages):
        if m['role']=='user':
            goals.append(str(m['content']))
        if m['role']!='assistant':
            continue
        pos+=1
        calls=m.get('tool_calls') or []
        if len(calls)!=1 or i+1>=len(messages):
            continue
        t=messages[i+1]
        if t['role']!='tool' or not calls[0].get('id') or calls[0]['id']!=t.get('tool_call_id'):
            continue
        fn=calls[0]['function']
        yield dict(i=i,pos=pos,goal=' | '.join(goals[-1:] if single else goals),
                   turn=len(goals),op=fn['name'],args=collect.parse_args(fn['arguments']),
                   raw=str(t['content']))
