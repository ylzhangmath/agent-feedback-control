"""More current information for public sensitivity analyses, no text retained."""
from extract import *
import numpy as np
from zlib import crc32
def enrich(src):
    import pyarrow.parquet as pq
    a=dict(np.load(DATA/'public.npz'))
    feats=np.zeros((len(a['y']),96),np.int16)
    exact=[]
    i=0
    for kind in FILES:
        path=src/(kind+'.parquet')
        verify(path)
        for block in pq.ParquetFile(path).iter_batches(64,columns=['transcript_id','turns']):
            for row in block.to_pylist():
                z=json.loads(row['turns'])
                key=sha(row['transcript_id'])[:20]
                for j in range(20,len(z)-1,20):
                    assert key==a['rid'][i] and j//2==a['step'][i]
                    exact.append(sha([z[k]['content'] for k in (0,j-1,j)]))
                    for pos,k in enumerate([0,j-1,j]):
                        # Action & reply bags, different banks. Current call only.
                        text=str(z[k]['content']).lower()[:640]
                        for term in set(WORD.findall(text)):
                            h=crc32(term.encode())
                            feats[i,pos*30+h%30]+=1 if (h//30)%2==0 else -1
                    reply=str(z[j]['content']).lower()
                    for offset,signal in enumerate(('score','point','already','nothing','you can','you have')):
                        feats[i,90+offset]=signal in reply
                    i+=1
    assert i==len(feats)
    np.savez_compressed(DATA/'sketch.npz',sketch=feats,exact=np.array(exact,dtype='S64'))
    print(i,'current text sketches')
if __name__=='__main__':enrich(Path(sys.argv[1]))
