"""Fast independent consistency checks; tables for within-task paired recall and lineage."""
from summarize import *
from retime import signed_d
from matched import recreate
def detailed():
    a=np.zeros((64,13),int);points=[]
    for item in loadlines(DATA/'live.jsonl'):
        i=IDS[item['key']];t=JOBS[i];s=fresh(t);es=item['events'];r=a[i];hist=[]
        for step,e in enumerate(es,1):
            z=update(s,e,t['permit'],step);hist.append(e)
            v,streak,gap=reference(t,hist);assert read(z)==v
            if e['offer']:r[5]+=1
            for h,n in enumerate((6,12)):
                short=recent(t,hist,n)
                old=read(dict(z,l=short['l'],h=short['h']))
                if e['offer']:
                    r[6+h]+=int(short['l']!=z['l'])
                    r[8+h]+=int(old[4]!=v[4])
                if v[2]:
                    r[1+h]+=int(old[2])
                    r[3+h]+=signed_d(hist,n,z)
            if v[2]:r[0]+=1
            if streak==2:points.append(dict(key=t['key'],step=step,lag=gap))
            if e['user'] and e['user'][2]:r[10]+=1
            if e['user'] and e['offer']:r[11]+=1
            if e['action'][0]=='write' and v[2] and v[4]:r[12]+=1
    res=[]
    for label,num,den in [('tail6',a[:,1],a[:,0]),('tail12',a[:,2],a[:,0]),('12_minus_6',a[:,2]-a[:,1],a[:,0]),
      ('signed6',a[:,3],a[:,0]),('signed12',a[:,4],a[:,0]),('predecessor_wrong6',a[:,6],a[:,5]),
      ('predecessor_wrong12',a[:,7],a[:,5]),('R_error6',a[:,8],a[:,5]),('R_error12',a[:,9],a[:,5])]:
        lo,hi=interval(num,den)
        res.append(dict(measure=label,numerator=num.sum(),denominator=den.sum(),rate=div(num.sum(),den.sum()),lo=lo,hi=hi))
    write(OUT/'sensitivity.csv',res);write(OUT/'onsets.csv',points)
    print('first alerts',len(points),'median and maximum delay',np.median([r['lag'] for r in points]),max(r['lag'] for r in points))
def audit():
    verify()
    assert len(read_table('trace'))==2048
    assert len(read_table('metrics'))==sum(1 for r in read_table('metrics') if int(r['n'])==sum(int(r[k]) for k in ('tp','tn','fp','fn','unknown')))
    for a in read_table('metrics'):
        if a['method'].endswith('?') or a['method'] in ('recursive','preplan+approval'):assert a['fp']==a['fn']=='0'
    for a in read_table('bounds'):
        assert 0<=int(a['forced'])<=int(a['ambiguous'])<=int(a['n'])
        if a['view'] in ('recursive','preplan+approval'):assert a['forced']==a['ambiguous']=='0'
        if a['domain']=='all' and a['query'] in set(AXES):
            b=next(r for r in read_table('metrics') if r['method']==a['view'] and r['domain']=='all' and r['source']=='matched' and r['query']==a['query'])
            assert int(b['fp'])+int(b['fn'])>=int(a['forced'])
    for d in GROUPS:
        holdout=d if d!='all' else 'pooled'
        minima=[r for r in read_table('minimum') if r['holdout']==holdout and r['query']=='DOR']
        assert {r['minimal'] for r in minima}=={'GPQKLH','GQKLAH'} and all(r['failed_blocks']=='0' for r in minima)
    for w in read_table('removal'):
        keys=w['minimal'].replace(w['drop'],'')
        a,es=recreate(w['key'],w['block'],w['first']);b,fs=recreate(w['key'],w['block'],w['second'])
        z,y=classify(a,es);v,u=classify(b,fs)
        assert observation(a,es,z,keys)==observation(b,fs,v,keys)
        assert y[2:]!=u[2:] and symbols(y[2:])==w['DOR1'] and symbols(u[2:])==w['DOR2']
    assert len(read_table('removal'))==12
    assert len(read_table('sets'))==128*7 and len(read_table('time_blocks'))==256*3*4*7
    assert len(read_table('continuation'))==192
    print('View bounds, abstentions, 128 sets, four held-out families, 12 matched witnesses and time panels OK')
if __name__=='__main__':detailed();audit()
