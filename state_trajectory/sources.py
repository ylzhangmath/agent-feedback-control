"""Fetch only published, revision-pinned parquet. No code from datasets is run."""
import hashlib,sys,subprocess,concurrent.futures
from pathlib import Path

REV='4303a43972e43af3dbd99735b5a8f16fcaaa860d'
FILES={
'textworld':(47368075,'4f0e877f9c994c7700b923ab23211e9bffc1c92a16c774a7b3ce7e29859bd888'),
'textworldexpress':(57162792,'7c763bab5c7f03475622e77b57d82383dbdf261ecab7c314b0a8e1c7b9f58e9c'),
'alfworld':(59228753,'d9cb387f2a9addc562dfab2a84f3551ee41d706e62523883be865c1dc88547fe'),
'scienceworld':(149797102,'2524e234fb62510c642a195ae37d265b10c8e26d8891401c27d9c4c2ed55fbb8')}
def verify(p):
    n,d=FILES[p.stem]
    with p.open('rb') as f:
        assert p.stat().st_size==n and hashlib.file_digest(f,'sha256').hexdigest()==d
def piece(params):
    p,i,j=params
    name=p.stem
    dst=p.with_suffix('.part'+str(i))
    if dst.exists() and dst.stat().st_size==j-i:return dst
    url=f'https://huggingface.co/datasets/ccui46/tale_suite_trajectories/resolve/{REV}/data/{name}/train.parquet'
    subprocess.run(['curl','-fsSL','--max-time','200','--retry','3','-r',f'{i}-{j-1}',url,'-o',str(dst)],check=True)
    assert dst.stat().st_size==j-i
    return dst
def fetch(folder):
    folder.mkdir(parents=True,exist_ok=True)
    with concurrent.futures.ThreadPoolExecutor(10) as pool:
        jobs={}
        for name,(n,d) in FILES.items():
            p=folder/(name+'.parquet')
            if p.exists() and p.stat().st_size==n:
                verify(p)
                continue
            start=p.stat().st_size if p.exists() else 0
            assert 0<=start<n
            size=4_000_000
            jobs[p]=[pool.submit(piece,(p,i,min(i+size,n))) for i in range(start,n,size)]
        for p,fs in jobs.items():
            parts=[f.result() for f in fs]
            with p.open('ab') as out:
                for f in parts:out.write(f.read_bytes())
            verify(p)
            print('Verified',p,flush=True)
if __name__=='__main__':fetch(Path(sys.argv[1]))
