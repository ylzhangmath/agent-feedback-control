"""Local Qwen policy. Store all decision logits, including ones used in exact expansion."""
from pathlib import Path
import hashlib,json,math,os,random
from lab import pack,sha,OUT

MODEL_REV="73e3e38d981303bc594367cd910ea6eb48349da8"
WEIGHTS="392e8d466d56100ada00eb82031fb854297fc9e389b7d303eba3af114e87bce2"
TOK_SHA="aeb13307a71acd8fe81861d94ad54ab689df773318809eed3cbe794b4492dae4"
SYSTEM=("You are a software release agent. Use the available tools to release working software. "
        "Prefer fixing problems indicated by the evidence. Return only the single letter for your next tool.")
TEMP=0.7

def probabilities(logits,temp=TEMP):
    e=[math.exp((x-max(logits))/temp) for x in logits]
    return [v/sum(e) for v in e]

def sample(dist,key):
    u=random.Random(sha(key+"|afc2_742")).random()
    for a,w in dist.items():
        u-=w
        if u<0:
            return a
    return list(dist)[-1]

class Local:
    def __init__(self,path):
        os.environ["HF_HUB_OFFLINE"]="1"
        os.environ["TOKENIZERS_PARALLELISM"]="false"
        import mlx.core as mx
        from mlx_lm import load
        import importlib.metadata as md
        self.mx=mx
        for filename,ref in [('model.safetensors',WEIGHTS),('tokenizer.json',TOK_SHA)]:
            with open(Path(path)/filename,"rb") as f:
                if hashlib.file_digest(f,"sha256").hexdigest()!=ref:
                    raise ValueError("Wrong model file")
        self.model,self.tok=load(str(Path(path).resolve()))
        self.model.eval()
        self.ids=[]
        for ch in "ABCDE":
            ids=self.tok.encode(ch,add_special_tokens=False)
            assert len(ids)==1
            self.ids.append(ids[0])
        self.meta=dict(model="mlx-community/Qwen3-0.6B-4bit",revision=MODEL_REV,
           weight_sha256=WEIGHTS,tokenizer_sha256=TOK_SHA,temperature=TEMP,system=SYSTEM,
           greedy=False,legal_token_ids=self.ids,device=str(mx.default_device()),
           libs={m:md.version(m) for m in ("mlx","mlx-lm","transformers","tokenizers")})

    def infer(self,text,n):
        messages=[{"role":"system","content":SYSTEM},{"role":"user","content":text}]
        template=self.tok.apply_chat_template(messages,add_generation_prompt=True,
                                              tokenize=False,enable_thinking=False)
        ids=self.tok.encode(template,add_special_tokens=False)
        mx=self.mx
        x=mx.array(ids)[None,:]
        # Use only the final hidden state for the vocabulary projection when
        # this Qwen checkpoint has tied word embeddings, as in the model card.
        if hasattr(self.model,"model") and hasattr(self.model.model,"embed_tokens") and not hasattr(self.model,"lm_head"):
            y=self.model.model(x)
            z=self.model.model.embed_tokens.as_linear(y[:,-1:,:])
        else:
            z=self.model(x)
        l=z[0,-1,mx.array(self.ids[:n])].astype(mx.float32)
        support=mx.sum(mx.softmax(z[0,-1].astype(mx.float32))[mx.array(self.ids[:n])])
        mx.eval(l,support)
        vals=l.tolist()
        if not all(math.isfinite(v) for v in vals):
            raise ValueError("Nonfinite tool logits")
        return dict(tokens=len(ids),input_sha=sha(pack(ids)),logits=vals,legal_mass=float(support.item()))

class Policy:
    def __init__(self,folder,model=None):
        self.folder=folder
        self.backend=model
        self.path=folder/"policy.jsonl"
        self.cache={}
        self.used=set()
        if self.path.exists():
            for line in self.path.read_text().splitlines():
                row=json.loads(line)
                assert row["id"]==sha(pack([SYSTEM,row["text"],row["choices"]]))
                self.cache[row['id']]=row
        if model:
            f=folder/"model.json"
            if f.exists() and json.loads(f.read_text())!=model.meta:
                raise RuntimeError("Model changed; choose a new output folder")
            f.write_text(json.dumps(model.meta,indent=2)+"\n")

    def score(self,text,choices):
        assert len(choices)==len(set(choices)) and 1<=len(choices)<=5
        h=sha(pack([SYSTEM,text,choices]))
        if h not in self.cache:
            if not self.backend:
                raise KeyError("Missing score "+h)
            data=self.backend.infer(text,len(choices))
            row=dict(id=h,text=text,choices=choices,**data)
            self.cache[h]=row
            with self.path.open("a") as f:
                f.write(pack(row)+"\n")
        self.used.add(h)
        row=self.cache[h]
        return h,dict(zip(choices,probabilities(row['logits'])))
