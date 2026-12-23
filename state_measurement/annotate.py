"""Optional local MLX replication, only showing blinded cards. Run once per fresh output directory."""
import os
import sys
import time
import hashlib
import importlib.metadata as md
from pathlib import Path
from cards import SYSTEM, OUT
from frames import dump, read, digest

MODELS = {
    'qwen': ('mlx-community/Qwen3-0.6B-4bit', '73e3e38d981303bc594367cd910ea6eb48349da8',
             '392e8d466d56100ada00eb82031fb854297fc9e389b7d303eba3af114e87bce2',
             'aeb13307a71acd8fe81861d94ad54ab689df773318809eed3cbe794b4492dae4'),
    'smol': ('mlx-community/SmolLM2-360M-Instruct-6bit', '642affd1f9e387d1b56c745894afc83795aebe1d',
             'e1d91f0b07639d97eda9ca1a2028c2030391e4c8dd50f2293db8884879ad5058',
             '7d27c493c729a66ecefc837280b05d948b1ed50d130eebdbf911b1b36cf38ed7')
}


def rotate(card):
    n = card['count']
    lines = card['text'].splitlines()
    options = lines[-n:]
    assert all(s.startswith(c + '. ') for c, s in zip('ABCDE', options))
    new = [c + '. ' + s[3:] for c, s in zip('ABCDE', options[1:]+options[:1])]
    return {**card, 'text': '\n'.join(lines[:-n] + new)}


def run(alias, path, output, rotated=False):
    os.environ.update(HF_HUB_OFFLINE='1', TOKENIZERS_PARALLELISM='false')
    import mlx.core as mx
    from mlx_lm import load
    from math import isfinite
    name, version, weights, vocab = MODELS[alias]
    for f, sha in zip(['model.safetensors', 'tokenizer.json'], [weights, vocab]):
        with (path / f).open('rb') as fp:
            assert hashlib.file_digest(fp, 'sha256').hexdigest() == sha
    model, tok = load(str(path))
    model.eval()
    ids = [tok.encode(c, add_special_tokens=False) for c in 'ABCDE']
    assert all(len(x) == 1 for x in ids)
    letters = mx.array([x[0] for x in ids])
    rows = list(read(OUT / 'blind.jsonl'))
    if rotated:
        rows = list(map(rotate, rows))
        alias += '_rotate'
    assert all(set(r) == {'text', 'count', 'id'} for r in rows)
    output.mkdir(exist_ok=True)
    out = output / (alias + '.jsonl')
    assert not out.exists()
    start = time.monotonic()
    with out.open('x') as fp:
        for pos in range(0, len(rows), 8):
            batch = rows[pos:pos+8]
            seq = []
            for r in batch:
                msg = [{'role': 'system', 'content': SYSTEM}, {'role': 'user', 'content': r['text']}]
                prompt = tok.apply_chat_template(msg, tokenize=False, add_generation_prompt=True, enable_thinking=False)
                seq.append(tok.encode(prompt, add_special_tokens=False))
            length = max(map(len, seq))
            x = mx.array([s + [0] * (length - len(s)) for s in seq])
            y = model.model(x)
            last = y[mx.arange(len(seq)), mx.array([len(s)-1 for s in seq])]
            z = model.model.embed_tokens.as_linear(last).astype(mx.float32)[:, letters]
            mx.eval(z)
            for r, vec, s in zip(batch, z.tolist(), seq, strict=True):
                scores = vec[:r['count']]
                assert all(map(isfinite, scores))
                fp.write(dump(dict(id=r['id'], sha=digest(s), tokens=len(s), scores=scores)) + '\n')
            if pos % 240 == 0:
                fp.flush()
                print(alias, pos, round(time.monotonic()-start, 1), flush=True)
    meta = dict(model=name, revision=version, device=str(mx.default_device()), system=SYSTEM, batch=8,
                seconds=time.monotonic()-start, weights=weights, vocab=vocab,
                libs={k: md.version(k) for k in ['mlx', 'mlx-lm', 'transformers', 'tokenizers']})
    (output / (alias + '.json')).write_text(dump(meta) + '\n')
    print(dump(meta), flush=True)


if __name__ == '__main__':
    run(sys.argv[1], Path(sys.argv[2]).resolve(), Path(sys.argv[3]), '--rotate' in sys.argv)
