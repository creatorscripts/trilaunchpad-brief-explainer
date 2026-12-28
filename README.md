# TriLaunchpad brief explainer

Weekly race-brief explainer reels for [triathlon.mx](https://triathlon.mx), rendered with [Remotion](https://www.remotion.dev).

- Make ("Brief Explainer · Weekly build") picks the race, writes the script, makes the ElevenLabs voice and sends a `repository_dispatch` (`render-brief`).
- `.github/workflows/render.yml` renders the MP4, publishes it under `docs/renders/` (GitHub Pages) and calls back the Make webhook.
- Payload: `{ run_key, props, vo_url, card_url, callback }` — `props` follows `sample-props.json` (`scenes` + `cuts` from the voice timestamps).

Local preview: `npm ci && cp sample-props.json props.json && npx remotion studio src/index.ts`.

## Flow story reel (2026-12-28)

`src/FlowStory.tsx`, `scripts/prepare_flow.py`, `scripts/scene-director-prompt.md`. The Make "SCENE DIRECTOR" (scenario 5009504, module 952) picks a scene type and on-screen words per shot; `prepare_flow.py` checks them against the voice, cuts out subjects, keeps titles off faces and times every element to its spoken word. Any weak scene falls back to a plain picture.
Story reels are published in Flow style (since 2026-12-28). The old StoryReel style is only the automatic backup when the Flow render fails or does not pass `scripts/check_flow.py`; that run then ends red as an alert.
