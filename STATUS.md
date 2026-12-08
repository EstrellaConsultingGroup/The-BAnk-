# STATUS

Read this file and RULES.md first on every run. The block between the AUTO markers is rewritten by the
pipeline; write notes outside it.

## Setup checklist

- [ ] Tools installed (`./setup.sh`, then `python -m pipeline doctor`)
- [ ] `.env` filled (see CONNECT.md)
- [ ] Composio: YouTube connected
- [ ] Upload-Post: Instagram connected (Reels post through Upload-Post, see config publish.routes)
- [ ] Composio: Apify connected (optional — the pipeline calls Apify directly with `APIFY_TOKEN`)
- [ ] Upload-Post: TikTok connected, `UPLOAD_POST_USER` set
- [ ] Composio tool slugs verified (`python -m pipeline composio-tools youtube --grep upload`)
- [ ] At least one streamer cleared in `streamers.yaml`
- [ ] Channel list approved by owner (prompt 2)
- [ ] `gates.dry_run` set to false after a successful test post

## Notes

- 

<!-- AUTO:START -->
_Auto-generated 2026-11-19T19:13:06+00:00 — edit notes outside this block._

**Gates:** gauntlet=on · owner approval=on · dry_run=on

### Posted links

_Nothing posted yet._
<!-- AUTO:END -->
