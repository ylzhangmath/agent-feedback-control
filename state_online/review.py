"""Paired, seed-level comparisons, with shifts kept separate from warm-up."""
import argparse,csv
import numpy as np
from cases6 import OUT,save
from engine import BUDGETS
from stream6 import CONFIGS

def read(run,table):
    with (OUT/run/(table+'.csv')).open() as f:
        return list(csv.DictReader(f))

def main(check=False):
    summaries=[]; paired=[]; adaptation=[]; timeline=[]
    seeds={}
    for cfg in CONFIGS:
        tag='fresh' if cfg.startswith('fresh') else 'primary'
        source=read(cfg,'summary')
        for r in source:
            if r['window']!='shift':continue
            fields=dict(stream=tag,scenario=cfg,method=r['arm'],budget=r['budget'])
            for k in ('success','utility','tests','undo','miss','brier_start','brier_end','ece',
                      'overconfident_miss','audit_extra'):
                fields[k]=float(r[k])
            score=[float(u['utility']) for u in source if u['arm']==r['arm'] and u['budget']==r['budget']
                   and u['window'] in ('s2','s3','s4','s5')]
            fields['worst_phase_net']=min(score)
            summaries.append(fields)
        for row in read(cfg,'seeds'):
            if row['window']!='shift':continue
            k=(cfg,row['arm'],int(row['budget']))
            seeds.setdefault(k,{})[row['seed']]=row
        if cfg not in ('primary','fresh'):continue
        blocks=read(cfg,'blocks')
        for b in BUDGETS:
            for arm in CONFIGS[cfg][0]:
                for j in range(1,7):
                    g=[z for z in blocks if z['arm']==arm and int(z['budget'])==b and int(z['phase'])==j]
                    assert [int(z['offset']) for z in g]==[0,32,64,96]
                    rec=dict(stream=cfg,arm=arm,budget=b,phase=j)
                    for m in ('success','utility','p_start','true_rate','brier_start','brier_end','miss','undo'):
                        rec[m+'_first32']=float(g[0][m])
                        rec[m+'_last64']=np.mean([float(x[m]) for x in g[-2:]])
                    adaptation.append(rec)
    for (cfg,ch,b),seq in seeds.items():
        base='fresh' if cfg.startswith('fresh') else ('blind' if cfg=='blind' else 'primary')
        for ref in ('frozen','online'):
            old=seeds[base,ref,b]
            assert seq.keys()==old.keys() and len(seq)==32
            row=dict(scenario=cfg,method=ch,budget=b,reference=ref)
            for m in ('success','utility','brier_end','undo','miss'):
                delta=np.array([float(seq[k][m])-float(old[k][m]) for k in seq])
                row[m+'_avg']=delta.mean()
                row[m+'_p10'],row[m+'_p90']=np.quantile(delta,[.1,.9])
                row[m+'_higher']=int(np.sum(delta>1e-7))
            paired.append(row)
    for k,v in [('comparisons',summaries),('paired',paired),('adaptation',adaptation)]:
        save(OUT,k+'.csv',v,check)
    print(len(summaries),'budget comparisons',len(paired),'paired differences')
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--check',action='store_true')
    main(ap.parse_args().check)
