#!/usr/bin/env python3
"""Reads the render payload (repository_dispatch client_payload or workflow_dispatch input), downloads
clips, photos and the voiceover into storyfilm/work/, writes manifest.json and exports env vars.

Payload: { run_key, callback, manifest }  where manifest (object or JSON string) holds:
  lang, athlete, end_line, read_more, music, tts_text, offsets, alignment, segments, climax,
  clip_urls [..], photo_urls [..], vo_url
"""
import json, os, re, sys, urllib.request

# from the event file, not from env: GitHub prints every env value of a step in the public log
ev = json.load(open(os.environ["GITHUB_EVENT_PATH"])) if os.environ.get("GITHUB_EVENT_PATH") else {}
p = ev.get("client_payload") or (ev.get("inputs") or {}).get("payload") or os.environ.get("CP") or os.environ.get("WD")
if not p:
    raise SystemExit("No payload")
for _ in range(2):
    if isinstance(p, str):
        p = json.loads(p)
m = p.get("manifest")
if isinstance(m, str):
    m = json.loads(m)
for k in ("run_key",):
    if not p.get(k):
        raise SystemExit(f"payload.{k} missing")
for k in ("tts_text", "offsets", "alignment", "segments", "vo_url"):
    if not m.get(k):
        raise SystemExit(f"manifest.{k} missing")
for k in ("offsets", "alignment", "segments"):
    if isinstance(m[k], str):
        m[k] = json.loads(m[k])
if isinstance(m.get("plan"), str):
    try:
        m["plan"] = json.loads(m["plan"]) if m["plan"].strip() else []
    except ValueError:
        m["plan"] = []
if m.get("plan"):
    m["karaoke"] = True

run_key = re.sub(r"[^a-z0-9-]", "-", str(p["run_key"]).lower())
wd = "storyfilm/work"
os.makedirs(wd, exist_ok=True)


def get(url, dest, min_bytes=2000):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 storyfilm"})
    with urllib.request.urlopen(req, timeout=120) as r:
        data = r.read()
    if len(data) < min_bytes:
        raise RuntimeError(f"too small ({len(data)} B)")
    open(dest, "wb").write(data)
    print(f"saved {dest} ({len(data)} B)")


get(m["vo_url"], f"{wd}/vo.mp3")
n = 0
for i, u in enumerate(m.get("clip_urls") or []):  # keep the number: the plan points at it
    if not u:
        continue
    try:
        get(u, f"{wd}/clip{i}.mp4", 20000); n += 1
    except Exception as e:  # a missing clip is not fatal; the renderer reuses others
        print(f"clip skipped: {e}")
m["clips"] = n
k = 0
for i, u in enumerate(m.get("photo_urls") or []):
    if not u:
        continue
    try:
        get(u, f"{wd}/photo{i}.jpg", 5000); k += 1
    except Exception as e:
        print(f"photo skipped: {e}")
m["photos"] = k
if n == 0 and k == 0:
    raise SystemExit("No clips and no photos could be downloaded")
music = str(m.get("music") or "rise")
if not os.path.exists(f"storyfilm/music/{music}.mp3"):
    m["music"] = "rise"
json.dump(m, open(f"{wd}/manifest.json", "w"), ensure_ascii=False)

cb = p.get("callback") or ""
if cb:
    print(f"::add-mask::{cb}")
with open(os.environ["GITHUB_ENV"], "a") as f:
    ver = os.environ.get("GITHUB_RUN_ID", "local")
    # unique name per render: GitHub Pages caches a path for 10 min, so a re-render under the same name would serve the old film
    f.write(f"RUN_KEY={run_key}\nFILE={run_key}-{ver}.mp4\nCALLBACK={cb}\n")
print(f"RUN_KEY={run_key} clips={n} photos={k}")
