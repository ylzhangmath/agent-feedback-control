"""No writes to the archive. Optional full prefix and public-source verification."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
import csv
from collections import Counter
import common as c
import blind
import extra
import links
import locations
import assess
import stress
import audit


def raw(apb,alf):
    draw=list(c.read('draw'))
    fresh=blind.select(apb)
    cards=blind.cards(apb,fresh)
    assert [dict(**r,card_sha=c.key(cards[r['id']])) for r in fresh]==draw
    assert extra.probes(apb)==list(c.read('probes'))
    assert list(links.dataset(apb,audit=True))==list(c.read('links'))
    print('Rebuilt all blind cards and probes. Physical truncation at every APB read OK.',flush=True)
    assert list(locations.records(alf,audit=True))==list(c.read('locations'))
    print('Replayed all ALFWorld listing traces and midpoint cuts.',flush=True)


def examples():
    # An identical answer can be an exclusion or a redundant check.
    q='My phone has no service at 555-111-2222'
    def event(pos,op,arg,reply):
        return dict(pos=pos,turn=1,goal=q,op=op,args=arg,raw=c.pack(reply))
    first=event(1,'get_customer_by_phone',{'phone':'555-111-2222'},dict(line_ids=['alpha','beta']))
    match=event(2,'get_details_by_id',{'id':'alpha'},dict(line_id='alpha',phone_number='555-111-2222'))
    other=event(3,'get_details_by_id',{'id':'beta'},dict(line_id='beta',phone_number='555-111-1111'))
    assert list(links.extract([first,other],False))[-1]['reason']=='exclude_candidate'
    assert list(links.extract([first,match,other],False))[-1]['reason']=='other_after_match'
    assert list(links.extract([first,other,other],False))[-1]['reason']=='unchanged'
    assert list(links.extract([first,other,{**other,'turn':2}],False))[-1]['gate']=='U'
    assert list(links.extract([event(1,'search',{'query':'line'},dict(result='phone'))],False))[0]['gate']=='U'
    goal=(2,'','cup','counter')
    reply='You arrive at table 1. On the table 1, you see a cup 1.'
    other='On the cart 1, you see a cup 2.'
    extra='On the cart 2, you see a cup 3.'
    events=[reply,reply,other,extra,'You pick up the cup 1 from the table 1.',
            'You move the cup 1 to the counter 1.','On the counter 1, you see a cup 1.']
    views=[v for v,_,_,_ in locations.observe(goal,events)]
    assert [v['gain'] for v in views]==[1,0,1,0,0] and views[-1]['need']==1
    assert views[3]['kind']=='alternative'
    s=assess.stats(assess.cmatrix('PPNX','PUUX'))
    assert s['decided']==2 and s['errors']==0 and s['unknown']==2 and s['U_P']==1 and not s['screen']


def verify():
    examples()
    original=c.OUT
    with TemporaryDirectory() as dest:
        c.OUT=Path(dest)
        try:
            rows=assess.evaluate()
            assert Counter(r['expert'] for r in rows)==dict(P=1211,N=150,X=845)
            assert len({(r['rid'],r['pos']) for r in rows})==2206
            assert len({r['task'] for r in rows})==104
            assert sum(r['witness'] for r in rows)==511
            assert all(not r['closed'] or r['effect_seen'] for r in rows)
            assert all(r['gate']==r['gate_open'] or r['closed'] for r in rows)
            cards=audit.join(rows)
            assert Counter(r['domain'] for r in cards)=={k:12 for k in {r['domain'] for r in rows}}
            locations.audit()
            stress.matched(rows)
            stress.world()
            for r in c.read('locations'):
                for e in r['events']:
                    assert (not e['pick'] or e['step']<e['pick']<=r['length'])
                    assert (not e['placed'] or 0<e['pick']<e['placed']<=r['length'])
                    assert e['gain']==min(e['gap'],e['unseen'])
            files=sorted(p.name for p in original.glob('*.csv'))
            assert files==sorted(p.name for p in c.OUT.glob('*.csv'))
            for file in files:
                assert (original/file).read_bytes()==(c.OUT/file).read_bytes(),file
            print('Matched',len(files),'CSV files including model votes, paired estimates and collision examples.')
        finally:
            c.OUT=original


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--raw',nargs=2,type=Path,metavar=('APB','ALFWORLD'))
    args=parser.parse_args()
    if args.raw:
        raw(*args.raw)
    verify()
