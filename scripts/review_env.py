#!/usr/bin/env python3
"""Takes the reviewer's address (payload.review or payload.opts.review) out of the render payload: masked, into GITHUB_ENV.
Also writes review-script.txt (what the voice says) for `review_flow.py watch`. Never fails a render."""
import json, os, re
try:
    ev = json.load(open(os.environ["GITHUB_EVENT_PATH"])); p = ev.get("client_payload") or (ev.get("inputs") or {}).get("payload") or {}
    for _ in range(2): p = json.loads(p) if isinstance(p, str) else p
    u = str(p.get("review") or (p.get("opts") or {}).get("review") or "")
    if re.fullmatch(r"https://hook\.us1\.make\.com/\w+", u): print(f"::add-mask::{u}"); open(os.environ["GITHUB_ENV"], "a").write(f"REVIEW={u}\n")
    m = p.get("manifest") or {}; m = json.loads(m) if isinstance(m, str) else m; q = p.get("props") or {}; q = json.loads(q) if isinstance(q, str) else q
    t = m.get("tts_text") or "\n".join(" ".join(str(s.get(k) or "") for k in ("label", "sub", "vo", "text", "line")) for s in q.get("scenes") or [])
    if not t.strip(): t = " ".join(str(w[0]) for w in q.get("words") or [])
    open("review-script.txt", "w").write(t or "(no script)")
except Exception as e: print("reviewer address not read:", type(e).__name__); open("review-script.txt", "a").write("(no script)")
