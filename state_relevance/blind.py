"""Select without outcomes. Reconstruct disposable cards in memory from the pinned public files."""
import re
import sys
from pathlib import Path
import common as c


def select(folder):
    prior={r['rid']:r['observations'] for r in c.shared.read('prefix')}
    pools=c.defaultdict(list)
    for rid,group,n,msgs in c.source(folder):
        for e,v in zip(c.stream(msgs,group=='bfcl'),prior.pop(rid),strict=True):
            assert e['i']==v['i']
            if e['op'] in c.lexicon.READ:
                pools[group].append(dict(hash=c.key(['round17',rid,e['i']]),rid=rid,i=e['i'],pos=e['pos'],
                        domain=group,long=int(n>=20),fresh=int(v['dk'][0])))
    assert not prior
    chosen=[]
    for group,people in sorted(pools.items()):
        seen=set()
        ordered=sorted(people,key=lambda r:r['hash'])
        for length,fresh in [(1,0),(1,1),(0,0),(0,1),(None,None)]:
            limit=3 if length!=None else 12-len(seen)
            for r in ordered:
                if limit and r['rid'] not in seen and (length is None or (length,fresh)==(r['long'],r['fresh'])):
                    seen.add(r['rid'])
                    chosen.append(r)
                    limit-=1
        assert len(seen)==12
    return [dict(id=f'C{i:02d}',**r) for i,r in enumerate(sorted(chosen,key=lambda r:r['hash']),1)]


def clean(s):
    s=' '.join(str(s).split())
    s=re.sub(r'[\w.+-]+@[\w.-]+','[mail]',s)
    s=re.sub(r'(?i)("(?:phone_number|phone|email|address1|address2|password|token|authorization|card_number)"\s*:\s*")[^"]*"',r'\1[masked]"',s)
    s=re.sub(r'\b(?:\+?1[- .]?)?\(?\d{3}\)?[ .-]?\d{3}[- .]?\d{4}\b','[number]',s)
    return s


def cut(s,n):
    s=clean(s)
    return s if len(s)<=n else s[:n*2//3]+' […] '+s[-n//3:]


def make(seq,single):
    now=seq[-1]
    earlier=seq[:-1]
    def action(e):
        return e['op']+' '+cut(c.pack(e['args']),105)
    hist=['t'+str(e['pos'])+' '+action(e)+' -> '+cut(e['raw'],85) for e in earlier[-3:]]
    same=[e for e in earlier if e['op']==now['op'] and e['args']==now['args']]
    p=same[-1] if same else None
    flags=('No previous identical call' if not p else 'Last same call t'+str(p['pos'])+
           (', identical reply' if clean(p['raw'])==clean(now['raw']) else ', reply differs'))
    return '\n'.join(['User'+(' (current turn)' if single else '')+': '+cut(now['goal'],480),
        'Earlier paired tools ('+str(len(earlier))+'), last three shown:',*hist,flags,
        'Now: '+action(now),'Result: '+cut(now['raw'],540)])


def cards(folder,chosen):
    lookup={r['rid']:r for r in chosen}
    result={}
    for rid,group,n,msgs in c.source(folder):
        if rid in lookup:
            row=lookup.pop(rid)
            seq=list(c.stream(msgs[:row['i']+2],group=='bfcl'))
            assert seq[-1]['i']==row['i'] and seq[-1]['pos']==row['pos']
            result[row['id']]=make(seq,group=='bfcl')
    assert not lookup
    return result


if __name__=='__main__':
    folder=Path(sys.argv[1])
    rows=select(folder)
    panels=cards(folder,rows)
    if len(sys.argv)==2:
        c.save('draw',[dict(**r,card_sha=c.key(panels[r['id']])) for r in rows])
    else:
        for r in rows[int(sys.argv[2])-1:int(sys.argv[3])]:
            print(r['id'],panels[r['id']])
