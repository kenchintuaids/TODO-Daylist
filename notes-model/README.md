# Notes model: meeting minutes into pointers

A small language model that runs and trains **on your laptop**. No API, no account, nothing leaves the computer.
It powers the **Notes** tab in Daybook.

## How it works

1. **Day one (no training):** the Notes tab can already make pointers with a basic summarizer.
2. **As you use it:** you paste minutes, get pointers, fix what's wrong, and save with
   "Teach the model with my edits" ticked. Each save adds one example (your minutes + your final pointers)
   to `notes-model/data/pairs.jsonl`.
3. **Training:** `python train.py` fine-tunes an open model (Flan-T5) on those examples, on your GPU.
4. From then on the Notes tab uses *your* model. Keep correcting and retrain whenever you like.

It can't learn from nothing: a few dozen examples is the minimum for a visible effect, and a hundred is better.
With very few examples it mostly adapts to *your style* (short, how you phrase owners and deadlines).

## One-time setup (Windows, NVIDIA GPU)

Open PowerShell in the `notes-model` folder.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
```
(Python 3.11 or 3.12 is the safe choice for PyTorch. Check with `py -0`. If PowerShell blocks the activate script, run
`Set-ExecutionPolicy -Scope Process Bypass` first.)

**Install PyTorch with CUDA.** Go to https://pytorch.org/get-started/locally/ , choose Stable, Windows, Pip, Python and the
newest CUDA option, then run the command it shows. Then:

```powershell
pip install -r requirements.txt
python -c "import torch; print(torch.cuda.is_available(), torch.cuda.get_device_name(0))"
```
That last line should print `True` and your GPU's name. If it prints `False`, the CPU build of PyTorch was installed:
redo the PyTorch step from the website's command.

**Download the base model once** (about 1 GB, needs internet this one time):

```powershell
python engine.py --download
```
After that nothing needs the internet. `start-notes-model.bat` even forces offline mode.

## Everyday use

1. Double-click **`start-notes-model.bat`** (or run `python server.py`). Leave the window open.
2. In Daybook, open the **Notes** tab. It should say **model running**.
3. Paste minutes, **Make pointers**, edit, **Save to notebook**.

The Notes tab works from `npm run dev` and from your deployed site, as long as the server is running on the same computer.
Chrome may ask whether the site can "connect to devices on your network". Choose **Allow**.
If your site has another address, start the server with
`$env:NOTES_ALLOWED_ORIGINS="https://your-site.app,http://localhost:5173"` first. Only listed sites may use it.

## Training

Aim for 30 or more saved examples (the Notes tab tells you the count).

1. Close the server window first. It holds the model in GPU memory and training needs that memory.
2. In the activated PowerShell:
   ```powershell
   python train.py
   ```
   It prints the loss for each epoch (lower is better), keeps the best epoch, and finishes by showing a few answers.
3. Start the server again. The Notes tab now says **your own trained model**.

Out of GPU memory? Try `python train.py --batch 1 --accum 8`, or a smaller model: `python train.py --base google/flan-t5-small`
(download it first with `$env:NOTES_BASE_MODEL="google/flan-t5-small"; python engine.py --download`).

Each training run starts again from the base model using *all* your examples. Your previous model is kept in `model.prev`
(swap the folder names to roll back).

You can also write examples by hand. One JSON object per line in `data/pairs.jsonl`, see `examples/pairs.example.jsonl`.

## Getting good results

- Fix **every** pointer list before saving. The model learns exactly what you save, mistakes included.
- Be consistent: the same short style each time (for example "Name to do X by day").
- Keep each set of minutes under about 350 words. Longer minutes are cut for training.
- If pointers come out odd early on, that's normal with few examples. They improve as the count grows.

## Your notes stay private

`data/` (your notes) and `model/` (a model trained on them) are in `.gitignore`, so git never uploads them.
A trained model can memorize its training text, so **don't remove those lines and don't put the folders on GitHub or Vercel**.
The server listens on `127.0.0.1` only, refuses unknown websites, and refuses odd Host headers.

## Troubleshooting

| You see | What to do |
|---|---|
| Notes tab says the model isn't running | Start `start-notes-model.bat`, then press **Check again**. |
| Notes tab says "base model (not trained on your notes yet)" | Normal before your first training run. |
| "Model ... is not on this computer yet" | Run `python engine.py --download` once. |
| Mode says `extractive` | PyTorch/Transformers aren't installed in this `.venv`, or the base model isn't downloaded. |
| `torch.cuda.is_available()` is `False` | The CPU build of PyTorch is installed. Reinstall from pytorch.org with CUDA. |
| `CUDA out of memory` while training | Close the server, then use the smaller settings above. |
| Browser can't reach the server from the deployed site | Allow the Chrome network prompt, and check `NOTES_ALLOWED_ORIGINS`. |

## Files

```
engine.py     turns minutes into pointers (3 modes: your model, base model, no model)
server.py     the local server the Notes tab talks to
train.py      fine-tunes the model on data/pairs.jsonl
tests/        automated checks (python -m pytest)
```
