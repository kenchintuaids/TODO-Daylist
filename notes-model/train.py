"""Fine-tune the pointer model on YOUR meeting notes. Everything runs on this computer.

    python train.py                      # reads data/pairs.jsonl, writes model/
    python train.py --epochs 12          # more passes over a small dataset
    python train.py --batch 1 --accum 8  # if the GPU runs out of memory
    python train.py --base google/flan-t5-small   # a smaller, faster model

Each line of data/pairs.jsonl is one example:
    {"notes": "the minutes you wrote", "pointers": ["first point", "second point"]}
The Notes page in Daybook adds a line here every time you save pointers with
"Teach the model" ticked, so the file fills up as you work.
"""
import argparse
import json
import math
import random
import shutil
import sys
import time
from pathlib import Path

import torch
from transformers import AutoModelForSeq2SeqLM, AutoTokenizer, get_linear_schedule_with_warmup

from engine import BASE_MODEL, MODEL_DIR, PROMPT, SEP, Pointerizer, clean_notes

HERE = Path(__file__).resolve().parent


def load_pairs(path):
    pairs = []
    for n, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
            notes = str(row["notes"]).strip()
            pointers = [str(p).strip() for p in row["pointers"] if str(p).strip()]
        except Exception:
            print(f"  skipping line {n}: not a valid example")
            continue
        if notes and pointers:
            pairs.append((notes, pointers))
    return pairs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(HERE / "data" / "pairs.jsonl"))
    ap.add_argument("--base", default=BASE_MODEL, help="a T5-family model (flan-t5-small/base/large) or a local folder")
    ap.add_argument("--out", default=str(MODEL_DIR))
    ap.add_argument("--epochs", type=int, default=8)
    ap.add_argument("--batch", type=int, default=2)
    ap.add_argument("--accum", type=int, default=4, help="gradient accumulation: effective batch = batch x accum")
    ap.add_argument("--lr", type=float, default=3e-4)
    ap.add_argument("--max-in", type=int, default=512)
    ap.add_argument("--max-out", type=int, default=200)
    ap.add_argument("--val", type=float, default=0.15, help="share of examples held back to check progress")
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    random.seed(args.seed)
    torch.manual_seed(args.seed)

    if not Path(args.data).exists():
        sys.exit(f"No training data at {args.data}. Save some pointers from the Notes page first.")
    pairs = load_pairs(args.data)
    print(f"{len(pairs)} usable examples in {args.data}")
    if len(pairs) < 8:
        sys.exit("Need at least 8 examples to train. Keep saving pointers from the Notes page (aim for 30 or more).")
    if len(pairs) < 30:
        print("  Note: under 30 examples. It will run, but expect only a light adjustment to your style.")

    device = "cuda" if torch.cuda.is_available() else "cpu"
    use_bf16 = device == "cuda" and torch.cuda.is_bf16_supported()
    print(f"Training on {device}" + (" (bf16)" if use_bf16 else ""))
    if device == "cpu":
        print("  No NVIDIA GPU found by PyTorch: this will be slow. Check the CUDA build of torch (see README).")

    try:
        tok = AutoTokenizer.from_pretrained(args.base, local_files_only=True)
        model = AutoModelForSeq2SeqLM.from_pretrained(args.base, local_files_only=True)
    except Exception as e:
        sys.exit(f"Base model '{args.base}' is not on this computer. Run `python engine.py --download` once. ({e})")
    model.to(device)

    clipped = 0

    def encode(notes, pointers):
        nonlocal clipped
        src = tok(PROMPT.format(notes=clean_notes(notes)), truncation=True, max_length=args.max_in)
        tgt = tok(text_target=SEP.join(pointers), truncation=True, max_length=args.max_out)
        if len(src["input_ids"]) >= args.max_in:
            clipped += 1
        return src["input_ids"], tgt["input_ids"]

    data = [encode(n, p) for n, p in pairs]
    if clipped:
        print(f"  {clipped} example(s) were longer than {args.max_in} tokens and got cut. Shorter minutes train better.")
    idx = list(range(len(data)))
    random.shuffle(idx)
    n_val = max(2, round(len(data) * args.val)) if len(data) >= 14 else 0
    val = [data[i] for i in idx[:n_val]]
    train = [data[i] for i in idx[n_val:]]
    val_notes = [pairs[i][0] for i in idx[:n_val]]
    print(f"train {len(train)} / check {len(val)}")

    def batches(rows, size):
        for i in range(0, len(rows), size):
            part = rows[i:i + size]
            w_in = max(len(a) for a, _ in part)
            w_out = max(len(b) for _, b in part)
            ids = torch.tensor([a + [tok.pad_token_id] * (w_in - len(a)) for a, _ in part])
            mask = torch.tensor([[1] * len(a) + [0] * (w_in - len(a)) for a, _ in part])
            lab = torch.tensor([b + [-100] * (w_out - len(b)) for _, b in part])
            yield {"input_ids": ids.to(device), "attention_mask": mask.to(device), "labels": lab.to(device)}

    opt = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=0.01)
    per_epoch = math.ceil(math.ceil(len(train) / args.batch) / args.accum)
    total = per_epoch * args.epochs
    sched = get_linear_schedule_with_warmup(opt, max(1, int(0.06 * total)), total)

    tmp = Path(str(args.out) + ".tmp")
    if tmp.exists():
        shutil.rmtree(tmp)
    best = float("inf")
    started = time.time()
    for epoch in range(1, args.epochs + 1):
        model.train()
        random.shuffle(train)
        run, steps = 0.0, 0
        opt.zero_grad()
        parts = list(batches(train, args.batch))
        for step, b in enumerate(parts, 1):
            with torch.autocast(device_type="cuda", dtype=torch.bfloat16, enabled=use_bf16):
                loss = model(**b).loss
            (loss / args.accum).backward()
            run += loss.item()
            steps += 1
            if step % args.accum == 0 or step == len(parts):
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                opt.step()
                sched.step()
                opt.zero_grad()
        tr = run / max(1, steps)

        va = None
        if val:
            model.eval()
            with torch.no_grad(), torch.autocast(device_type="cuda", dtype=torch.bfloat16, enabled=use_bf16):
                losses = [model(**b).loss.item() for b in batches(val, args.batch)]
            va = sum(losses) / len(losses)
        score = va if va is not None else tr
        saved = ""
        if score < best or not val:  # with a check set keep the best epoch; without one keep the latest
            best = score
            tmp.mkdir(parents=True, exist_ok=True)
            model.save_pretrained(tmp)
            tok.save_pretrained(tmp)
            saved = "  <- saved"
        shown = f"check loss {va:.3f}" if va is not None else "no check set"
        print(f"epoch {epoch:>2}/{args.epochs}  train loss {tr:.3f}  {shown}  ({time.time() - started:.0f}s){saved}")

    out = Path(args.out)
    prev = Path(str(out) + ".prev")
    if out.exists():  # keep the previous model so you can roll back
        if prev.exists():
            shutil.rmtree(prev)
        out.rename(prev)
    tmp.rename(out)
    print(f"\nSaved to {out}" + (f" (previous model kept in {prev})" if prev.exists() else ""))

    print("\nA few answers from the new model:")
    del model
    if device == "cuda":
        torch.cuda.empty_cache()
    pz = Pointerizer()
    for notes in (val_notes or [p[0] for p in pairs])[:3]:
        print("\nMINUTES:", notes[:240].replace("\n", " "), "...")
        for p in pz.pointers(notes):
            print("  -", p)
    print("\nRestart the server (or press Reload model in the Notes page) to use the new model.")


if __name__ == "__main__":
    main()
