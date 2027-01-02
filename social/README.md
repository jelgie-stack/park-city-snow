# Social posts (dry run)

Decides when the forecast deserves a post, writes it and draws the picture. **It can't publish anything yet.**

- `lines.json`: the jokes. `{…}` blanks are filled from `data.json`; `when` lists what must be true for a line to be used.
- `posts.py`: the posting rules (limits at the top) and captions.
- `card.html`, `render.py`: the 1080 × 1350 picture.
- `dry_run.py`: replays the rules over this season's saved forecasts and writes `preview/index.html`.

```bash
uv run --with pillow social/dry_run.py
python3 -m unittest discover social
```
