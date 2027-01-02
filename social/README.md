# Social posts

Decides when the forecast deserves a post, writes it, draws the picture and puts it in [Buffer](https://buffer.com) as drafts. **It can't publish:** a person approves each post in Buffer.

- `lines.json`: the jokes. `{…}` blanks are filled from `data.json`; `when` lists what must be true for a line to be used.
- `posts.py`: the posting rules (limits at the top) and captions.
- `card.html`, `render.py`: the 1080 × 1350 picture.
- `buffer.py`, `draft.py`: make the drafts. `log.json` (made on the first draft) remembers past posts.
- `dry_run.py`: replays the rules over this season's saved forecasts and writes `preview/index.html`.
- `../.github/workflows/social.yml`: runs `draft.py` after each forecast refresh.

```bash
uv run --with pillow social/draft.py --dry-run
uv run --with pillow social/dry_run.py
python3 -m unittest discover social
```

## What happens to a draft

- **You publish or schedule it:** it is never touched again. Choose Publish now; a queued post keeps its old numbers.
- **You edit it:** it is yours, and is left alone.
- **You delete all of them:** that story is dropped, and nothing else is drafted that day.
- **You do nothing:** it is replaced when the numbers change, and removed when the story no longer holds or the day ends.

## Turning it on

1. In Buffer, connect the three Park City Pow accounts. Accounts with any other name are ignored.
2. Buffer, Settings, API: make a key that can read the account, read and write posts, and read and write assets.
3. GitHub, Settings, Secrets and variables, Actions: add the secret `BUFFER_API_KEY` and the variable `SOCIAL_DRAFTS` = `on`.

**Off switch:** set `SOCIAL_DRAFTS` to anything else. The key lasts a year at most; when it runs out, the workflow fails and GitHub emails you.
