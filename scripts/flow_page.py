#!/usr/bin/env python3
"""docs/flow/index.html: every Flow render next to the published version of the same story.
usage: flow_page.py [file.mp4 just rendered]"""
import glob, html, json, os, subprocess, sys, urllib.parse
D = "docs/renders/story"; os.makedirs("docs/flow", exist_ok=True); J = "docs/flow/rates.json"
R = json.load(open(J)) if os.path.exists(J) else {}
if len(sys.argv) > 1:
    f = sys.argv[1]
    R[f] = {k: subprocess.run([sys.executable, "scripts/change_rate.py", p], capture_output=True, text=True).stdout.strip() if os.path.exists(p) else "" for k, p in (("a", f"{D}/{f}"), ("b", f"{D}/flow/{f}"))}
    json.dump(R, open(J, "w"), indent=1)
rows = ""
for p in sorted(glob.glob(f"{D}/flow/*.mp4"), key=lambda x: x[-16:], reverse=True):
    f = os.path.basename(p); q = urllib.parse.quote(f); r = R.get(f, {})
    t = html.escape(f.split("triathlon-news-")[-1].rsplit("-", 1)[0].replace("-", " ").capitalize())
    v = lambda src, lab, x: f'<figure><video controls playsinline preload="metadata" src="../renders/story/{src}"></video><figcaption>{lab}{" · " + x + " visual changes per second" if x else ""}</figcaption></figure>'
    rows += f'<section><h2>{t}</h2><div>{v(q, "Current style", r.get("a", "")) if os.path.exists(f"{D}/{f}") else ""}{v("flow/" + q, "Flow style", r.get("b", ""))}</div></section>'
open("docs/flow/index.html", "w").write(f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex"><title>Flow style A/B</title>
<style>body{{margin:0;padding:32px 20px 80px;background:#F3ECE0;color:#1E2B2F;font:17px/1.5 system-ui,sans-serif}}main{{max-width:860px;margin:auto}}h1{{font-size:34px;letter-spacing:-.02em;margin:0 0 6px}}h2{{font-size:20px;margin:44px 0 14px}}section div{{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:22px}}figure{{margin:0}}video{{width:100%;aspect-ratio:9/16;border-radius:16px;background:#1E2B2F}}figcaption{{margin-top:8px}}</style></head><body><main><h1>Flow style A/B</h1><p>The same story in the current reel style and in the new Flow style. Since 28 December 2026 the Flow style is the one that is published.</p>{rows}</main></body></html>''')
