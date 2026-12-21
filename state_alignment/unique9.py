"""Sensitivity to reused negative controls. Group by the whole prefix before reading labels."""
from stats9 import *
def unique(cards,results):
    group={}
    for card,result in zip(cards,results,strict=True):
        k=sha([card['task'],card['events']]);assert card['id']==result['id']
        if k not in group:
            group[k]=result
        else:
            prev=group[k]
            assert prev['truth']==result['truth'] and prev['models']==result['models']
    return list(group.values())
if __name__=='__main__':
    x=unique(loadlines(DATA/'cases.jsonl'),loadlines(DATA/'scores.jsonl'))
    write(OUT/'distinct.csv',scoring(x))
    assert len(x)==1008
    print('distinct task/prefix combinations',len(x))
