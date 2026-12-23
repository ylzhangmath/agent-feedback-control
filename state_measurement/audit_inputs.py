"""Optional exact comparison against the source parquet and local tokenizers; no model calls."""
import argparse
import gzip
import os
from pathlib import Path
from annotate import SYSTEM, rotate
from frames import HERE, digest, read
from public import read_rows


def audit(path, qwen, smol):
    with gzip.open(HERE / 'data/public.jsonl.gz', 'rt') as f:
        import json
        rows = list(map(json.loads, f))
    assert list(read_rows(path)) == rows
    print('matched raw TALES derived inputs', len(rows), flush=True)
    os.environ.update(HF_HUB_OFFLINE='1', TOKENIZERS_PARALLELISM='false')
    from transformers import AutoTokenizer
    for name, model in [('qwen', qwen), ('smol', smol)]:
        tok = AutoTokenizer.from_pretrained(str(model), local_files_only=True)
        for suffix in ['', '_rotate']:
            data = HERE / 'data'
            records = read(data / (name+suffix+'.jsonl'))
            n = 0
            for card, rec in zip(read(data / 'blind.jsonl'), records, strict=True):
                if suffix:
                    card = rotate(card)
                msg = [{'role': 'system', 'content': SYSTEM}, {'role': 'user', 'content': card['text']}]
                prompt = tok.apply_chat_template(msg, tokenize=False, add_generation_prompt=True, enable_thinking=False)
                seq = tok.encode(prompt, add_special_tokens=False)
                assert card['id'] == rec['id'] and rec['tokens'] == len(seq) and digest(seq) == rec['sha']
                n += 1
            print(name+suffix, 'matched prompts', n)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    for k in ['path', 'qwen', 'smol']:
        p.add_argument(k, type=Path)
    audit(**vars(p.parse_args()))
