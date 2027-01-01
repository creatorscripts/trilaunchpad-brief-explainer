#!/usr/bin/env python3
"""Race brief in Flow style, hosted by the founder cartoon.

usage: prepare_brief_flow.py   (after scripts/prepare.mjs: needs props.json, public/card.png, public/vo.mp3)
Turns the brief payload into FlowStory scenes. No model is asked: every scene comes from the payload fields and lands on
the spoken word. Word times come from props.words ([[word, start, end]], built in Make); without them whisper listens.
Anything missing (coordinates, costs, tips) only removes its scene. Writes brief-flow-{props,cover}.json, -beats.txt, .env
"""
import json, math, os, re, shutil, subprocess, sys, zlib
import cv2
import numpy as np
from PIL import Image, ImageDraw

A, OUT, FPS = "assets/brief-flow", "public/bf", 30
p = json.load(open("props.json")); T = float(p["totalSec"]); key = os.environ.get("RUN_KEY") or p.get("slug") or "brief"
shutil.rmtree(OUT, ignore_errors=True); os.makedirs(OUT)
BRAND = [(r"\biron\s?man\b", "the race"), (r"\b70\.?3\b", "half distance"), (r"\b140\.?6\b", "full distance"), (r"\bT100\b", "the race")]
def clean(s):
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    for a, b in BRAND: s = re.sub(a, b, s, flags=re.I)
    return s
cap = lambda s: s[:1].upper() + s[1:]
norm = lambda w: re.sub(r"[^a-z0-9.]", "", str(w).lower().replace("ó", "o").replace("á", "a").replace("é", "e").replace("í", "i").replace("ú", "u").replace("ñ", "n")).strip(".")

# ---------- words ----------
UNITS = {w: n for n, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split())}
TENS = {w: 10 * (n + 2) for n, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split())}
ORD = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6, "seventh": 7, "eighth": 8, "ninth": 9, "tenth": 10, "eleventh": 11, "twelfth": 12, "thirteenth": 13, "fourteenth": 14, "fifteenth": 15, "sixteenth": 16, "seventeenth": 17, "eighteenth": 18, "nineteenth": 19, "twentieth": 20, "thirtieth": 30}
def small(k):
    if k in UNITS: return UNITS[k]
    if k in TENS: return TENS[k]
    a, _, b = k.partition("-")
    return TENS[a] + UNITS[b] if a in TENS and b in UNITS else TENS[a] + ORD[b] if a in TENS and b in ORD else None
def merge(ws):
    """spoken numbers -> digits (seven hundred fifty -> 750, twenty-one point one -> 21.1, March twenty-first -> 21)"""
    res, i, k = [], 0, lambda w: re.sub(r"[^a-z\-]", "", w.lower())
    while i < len(ws):
        j, total, cur, dec, seen = i, 0, 0, None, []
        while j < len(ws):
            q = k(ws[j][0]); v = small(q)
            if v is None and q in ORD: v = ORD[q] if j > i or (res and norm(res[-1][0])[:3] in MON) else None
            if q == "point" and seen and j + 1 < len(ws) and small(k(ws[j + 1][0])) is not None: dec = ""
            elif q in ("hundred", "thousand") and seen:
                if q == "hundred": cur = max(1, cur) * 100
                else: total += max(1, cur) * 1000; cur = 0
            elif q == "and" and seen and isinstance(seen[-1], str) and j + 1 < len(ws) and small(k(ws[j + 1][0])) is not None: pass
            elif v is None: break
            elif dec is not None: dec += str(v)
            elif len(seen) == 1 and seen[0] in (19, 20) and v >= 10: cur = seen[0] * 100 + v
            else: cur += v
            seen.append(v if v is not None else q); j += 1
            if re.search(r"[.,;:!?]$", ws[j - 1][0]): break
        if seen and (total + cur > 10 or dec or (res and norm(res[-1][0])[:3] in MON)):
            n = total + cur; tail = re.search(r"[.,;:!?]*$", ws[j - 1][0]).group(0)
            res.append([(f"{n}" if 1900 <= n <= 2100 else f"{n:,}") + (f".{dec}" if dec else "") + tail, ws[i][1], ws[j - 1][2]]); i = j
        else: res.append(list(ws[i][:3])); i += 1
    return res
MON = "jan feb mar apr may jun jul aug sep oct nov dec".split()
W = p.get("words")
if not (isinstance(W, list) and len(W) > 20):
    from faster_whisper import WhisperModel
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", "public/vo.mp3", "-f", "s16le", "-ac", "1", "-ar", "16000", "-"], capture_output=True, check=True).stdout
    segs, _ = WhisperModel("small", device="cpu", compute_type="int8").transcribe(np.frombuffer(raw, np.int16).astype(np.float32) / 32768, word_timestamps=True, beam_size=5)
    W = [[w.word.strip(), round(w.start, 2), round(w.end, 2)] for s in segs for w in s.words if w.word.strip()]
    print("no word times in the payload: whisper used")
i, X = 0, []
while i < len(W):  # "triathlon dot m x" / "triathlon .mx." -> triathlon.mx
    a = [norm(w[0]) for w in W[i:i + 4]]
    n = 4 if a == ["triathlon", "dot", "m", "x"] else 2 if len(a) > 1 and a[0] == "triathlon" and a[1] == "mx" else 3 if a[:3] == ["triathlon", "dot", "mx"] else 0
    if n: X.append(["triathlon.mx", W[i][1], W[i + n - 1][2]]); i += n
    else: X.append(W[i]); i += 1
W = merge(X)
def num(w):
    s = str(w).replace(",", ""); m = re.match(r"\$?(\d+(?:\.\d+)?)", s)
    return float(m.group(1)) if m else (float(small(re.sub(r"[^a-z\-]", "", s.lower()))) if small(re.sub(r"[^a-z\-]", "", s.lower())) is not None else None)

ids, cuts = p["scenes"], [0] + [float(c) for c in p["cuts"]] + [T]
SEG = {s: [w for w in W if cuts[k] - 0.12 <= w[1] < cuts[k + 1] - 0.12] for k, s in enumerate(ids)}
for k, s in enumerate(ids):  # a scene starts with its first word, never after it
    if k and SEG[s]: cuts[k] = SEG[s][0][1]
def sentences(ws):
    r, cur = [], []
    for w in ws:
        cur.append(w)
        if re.search(r"[.!?]$", w[0]): r.append(cur); cur = []
    return r + ([cur] if cur else [])
said = lambda ws: " ".join(w[0] for w in ws).lower()
at = lambda ws, test, dflt: next((w[1] for w in ws if test(w)), dflt)

# ---------- pictures ----------
def pic(kind, other=0):
    """one of the library pictures of this kind; the race decides which, so weeks differ"""
    L = sorted(f for f in os.listdir(A) if re.fullmatch(kind + r"\d+\.jpg", f)); f = L[(zlib.crc32((key + kind).encode()) + other) % len(L)]
    if not os.path.exists(f"{OUT}/{f}"): shutil.copy(f"{A}/{f}", f"{OUT}/{f}")
    return f"bf/{f}"
pool = "pool" in (said(W) + " " + " ".join(str(l.get("note")) for l in p["legs"])).lower() and not re.search(r"open[- ]water|ocean|\bsea\b|\blake\b|\bgulf\b|\bbay\b", said(SEG.get("legs", []) + SEG.get("hook", [])))
water, water2 = pic("pool" if pool else "open"), pic("pool" if pool else "open", 1); DISC = lambda d: {"SWIM": water, "BIKE": pic("bike")}.get(d, pic("run"))
HEAD = {"excited": (85, 800), "intrigued": (119, 800), "shocked": (100, 800), "proud": (117, 730), "amused": (119, 800), "loop": (119, 740)}
def host(n):
    d = f"{OUT}/{n}"
    if not os.path.isdir(d):
        if n == "loop": shutil.copytree(f"{A}/founder/loop", d)
        else:
            os.makedirs(d); a = cv2.imread(f"{A}/founder/{n}.webp", cv2.IMREAD_UNCHANGED); amp = 2.4 if n == "excited" else 1.0
            for k in range(48):
                q = k / 47; M = cv2.getRotationMatrix2D((540, 1700), math.sin(q * math.pi * 2) * 1.1 * amp, 1 + 0.006 * math.sin(q * math.pi * 4) * amp); M[1, 2] -= abs(math.sin(q * math.pi * 3)) * 9 * amp
                cv2.imwrite(f"{d}/{k:03d}.webp", cv2.warpAffine(a, M, (1080, 1920), flags=cv2.INTER_CUBIC, borderValue=(0, 0, 0, 0)), [cv2.IMWRITE_WEBP_QUALITY, 88])
    return dict(dir=f"bf/{n}", n=len(os.listdir(d)), synced=False, top=HEAD[n][0], chin=HEAD[n][1])
def low_host(n):
    """the founder standing low in front of a big number"""
    f = f"{OUT}/low-{n}.png"
    if not os.path.exists(f):
        a = Image.open(f"{A}/founder/{n}.webp").convert("RGBA"); c = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0)); c.paste(a, (20, 905 - 119), a); c.save(f)
    return f"bf/low-{n}.png"
def race_card():
    """map and race name only: the small print of the card (date, distances) is not repeated here"""
    c = Image.open("public/card.png").convert("RGB"); c = c.resize((1000, round(c.height * 1000 / c.width)), Image.LANCZOS); a = np.asarray(c).astype(int); end = 925
    for y in range(780, min(1200, c.height - 1)):
        r, g, b = a[y, 62]
        if r > 220 and g < 140 and b < 140: end = y - 24; break  # first bullet = end of the name
    top = max(0, end - 775); c = c.crop((0, top, 1000, end)); h = round((end - top) * .94); c = c.resize((940, h), Image.LANCZOS)
    m = Image.new("L", (940, h), 0); ImageDraw.Draw(m).rounded_rectangle((0, 0, 939, h - 1), 40, fill=255)
    f = Image.new("RGB", (1080, 1920), "#008F89"); f.paste(c, (70, 1428 - h), m); f.save(f"{OUT}/card.jpg", quality=93); return "bf/card.jpg"
card = race_card()

# ---------- scenes ----------
S = []
def add(type, s, **k): S.append(dict(type=type, s=round(float(s), 2), **k)); return S[-1]
fmt = lambda v: f"{v:,.1f}".rstrip("0").rstrip(".") if v % 1 else f"{int(v):,}"
LEGS = [dict(d=str(l["disc"]).upper(), v=float(l["dist"]), u=l["unit"], note=clean(l.get("note"))) for l in p["legs"]]
VERB = {"SWIM": "swim", "BIKE": "bike", "RUN": "run"}
short = lambda l: f"{fmt(l['v'])} {l['u']}"

# hook lines: the last line may finish the sentence of the second
H = [clean(x) for x in ([p["hook"]] if isinstance(p["hook"], str) else p["hook"])] + ["", "", ""]; l1, l2, punch = H[0], H[1], H[2]
if l2 and punch and not re.search(r"[.!?]$", l2) and punch[0].islower(): l2, punch = f"{l2} {punch}".rstrip("."), ""
if not l2: l2, punch = punch, ""
punch = punch.rstrip(".")

# card: race name, place, date
C = SEG["card"]; place = [x.strip() for x in re.split(r"[,;]", str(p.get("place") or "")) if x.strip()]; city = clean(p.get("city") or (place[0] if place else ""))
if city.isupper(): city = city.title()
year = at(C, lambda w: re.match(r"20\d\d", w[0]), None); mon = at(C, lambda w: norm(w[0])[:3] in MON and norm(w[0]) in ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"), None)
first = norm(city.split()[0]) if city else "-"; first = norm(city.split()[1]) if first in ("the", "la", "el", "los", "las", "san", "st") and len(city.split()) > 1 else first
hits = [k for k, w in enumerate(C) if norm(w[0]) == first and w[1] > .8 and (mon is None or w[1] < mon)]
tp = None
if hits:
    k = hits[-1]; tp = C[k - 1][1] if k and len(city.split()) > 1 and norm(C[k - 1][0]) == norm(city.split()[0]) else C[k][1]
    tp = max(tp, 2.3)  # the hook needs its time on screen
    if (mon or cuts[1]) - tp < 1.1: tp = None
lat, lng = (float(p.get(k) or "nan") for k in ("lat", "lng")); geo = None
if tp and math.isfinite(lat) and math.isfinite(lng) and (lat or lng):
    r = subprocess.run(["node", "scripts/country-at.mjs", str(lng), str(lat)], capture_output=True, text=True).stdout.strip()
    if "|" in r: geo = r.split("|")
end_name = tp or mon or cuts[1]
o = add("talk", 0, img=card, room=water, title=l1, titleAt=-.6, plate=l2, plateAt=-.3, hook=True, pipY=960, presenter=host("excited"))
if end_name > 3.4: o["pipFrom"] = round(min(2.3, end_name - 1.4), 2)
if geo:
    cc, nm = geo; nm = {"United States of America": "USA", "United Arab Emirates": "UAE"}.get(nm, nm)
    if nm == "USA" and len(place) > 2 and len(place[1]) < 16: nm = f"{place[1]}, USA"
    a2 = next((w[1] for w in C if w[1] > tp + .5 and (mon is None or w[1] < mon) and norm(w[0]) not in norm(city)), tp + .7)
    add("map", tp, img=card, place=city, country=nm, titleAt=round(tp + .08, 2), plateAt=round(a2, 2), lon=lng, lat=lat, countryId=cc)
dm = re.match(r"(\w+) (\d+) (\w+) (\d{4})", str(p.get("dateLine") or ""))
if dm and mon and cuts[1] - mon > 1.2:
    add("photo", mon, img=pic("date"), band="top", ty=330, title=f"{dm[3]} {dm[2]}", titleAt=mon, plate=dm[4], plateAt=year or mon + .8)

# hook: weeks to go, then the rest of the line
K = SEG["hook"]; n = re.search(r"(\d+)\s*week", str(p.get("kicker") or "")); hs = cuts[1]; tail = []
if n:
    n = int(n[1]); a = at(K, lambda w: num(w[0]) == n, None); SS = sentences(K)
    if a is not None:
        k = next(j for j, s in enumerate(SS) if any(w[1] == a for w in s)); tail = [w for s in SS[k + 1:] for w in s]
        if not tail:  # one long sentence: "twelve weeks to prepare, and the swim is in a pool"
            z = next((q for q, w in enumerate(K) if w[1] > a + .9 and norm(w[0]) in ("and", "but", "so", "though") and K[-1][2] - w[1] > 1.2), None)
            if z: tail = K[z:]
        add("number", hs, img=pic("bike", 1), cut=low_host("intrigued"), band="top", value=n, unit="weeks to go", titleAt=a, plateAt=a + .3)
    else: tail = K
else: tail = K
if tail and (tail[0][1] > hs + 1 or not n or a is None):
    s0 = tail[0][1] if S[-1]["type"] == "number" else hs; dur = cuts[2] - s0; pw = at(tail, lambda w: norm(w[0]) == "pool", None)
    if dur > 1.2:
        if pw and pool: add("strike", s0, img="bf/open.jpg", band="top", title="Open water", titleAt=s0 + .08, plate="It's a pool", plateAt=max(pw - .1, s0 + .5)); shutil.copy(f"{A}/open1.jpg", f"{OUT}/open.jpg")
        elif punch: add("photo", s0, img=water2, band="top", ty=330, title=punch, titleAt=s0 + .15, punchAt=round(s0 + dur * .55, 2) if dur > 2.2 else None)
        else: add("photo", s0, img=water2, band="top", punchAt=round(s0 + dur * .5, 2))

# legs
L = SEG["legs"]; j0, starts = 0, []
WORDS = {"SWIM": ("swim", "swimming"), "BIKE": ("bike", "ride", "cycle", "biking", "cycling", "riding"), "RUN": ("run", "running")}
for l in LEGS:
    nk = next((k for k in range(j0, len(L)) if num(L[k][0]) is not None and abs(num(L[k][0]) - l["v"]) < .06), None); dk = next((k for k in range(j0, len(L)) if norm(L[k][0]) in WORDS.get(l["d"], ())), None)
    c = [k for k in (nk, dk) if k is not None and (k - j0 < 12)]
    starts.append((L[min(c)][1], L[nk][1] if nk is not None else L[min(c)][1] + .3) if c else None); j0 = max(c) + 1 if c else j0
b0, b1 = cuts[2], cuts[3]
if any(s is None for s in starts) or any(y[0] - x[0] < .8 for x, y in zip(starts, starts[1:])):
    starts = [(b0 + (b1 - b0) * k / len(LEGS), b0 + (b1 - b0) * k / len(LEGS) + .3) for k in range(len(LEGS))]; print("legs: words not matched, even spacing")
for k, (l, (s0, a)) in enumerate(zip(LEGS, starts)):
    s0 = b0 if k == 0 else s0; u = {"m": "meters", "mi": "miles"}.get(l["u"], l["u"]); nt = l["note"] if 2 < len(l["note"]) <= 18 else ""
    if k == 1: add("route", s0, img=DISC(l["d"]), value=l["v"], decimals=int(l["v"] % 1 > 0), unit=f"{u[:-1] if l['u'] in ('m', 'mi') else u} {VERB.get(l['d'], '')}".strip(), titleAt=a, plate=nt, plateAt=a + .55, steps=[f"{cap(VERB.get(x['d'], ''))} {short(x)}" for x in LEGS[:k]])
    else: add("number", s0, img=DISC(l["d"]), band="top", value=l["v"], decimals=int(l["v"] % 1 > 0), unit=f"{u[:-1] if l['u'] in ('m', 'mi') else u} {VERB.get(l['d'], '')}", titleAt=a, plateAt=a + .35)

def timed(texts, ws, t0, t1, need=True):
    """each text at the moment it is spoken; texts nobody says are left out"""
    r, last = [], t0 - 1
    for x in texts:
        tk = {norm(z)[:5] for z in x.split() if len(norm(z)) > 3 and norm(z) not in ("your", "with", "check", "dont", "then")}; h = [w for w in ws if w[1] > last + .6 and len(norm(w[0])) > 3 and norm(w[0])[:5] in tk]
        if h and len({norm(w[0])[:5] for w in h}) * 2 >= len(tk): r.append(dict(text=x, at=round(h[0][1] - .1, 2))); last = h[0][1]
    return r[:3]
DO = set("check practice practise start go rest slow find pace breathe sight bring pack keep take ride walk drink fuel float ask train hold stay use wear warm swim run settle save build read learn plan confirm ease relax aim try test look pick".split())
def spotlight(ws, s0, s1):
    SS = sentences(ws); brk = SS[1][0][1] if len(SS) > 1 else s0 + min(2.6, (s1 - s0) * .4); brk = brk if 1.3 < brk - s0 < 5 else s0 + min(2.6, (s1 - s0) * .4); ti = p.get("spotlightTitle") or []; ti = [ti] if isinstance(ti, str) else ti; ti = [clean(x).rstrip(".") for x in ti] + ["", ""]
    add("talk", s0, img=DISC(p.get("spotlightDisc", "SWIM")), title=ti[0], titleAt=s0 + .1, plate=ti[1], plateAt=s0 + .75, presenter=host("shocked"))
    if s1 - brk < 1.6: return
    it, c, rest = [], [], [w for w in ws if w[1] >= brk - .05]
    for w in rest + [["and", s1, s1]]:  # short commands exactly as spoken: Start easy, Slow down, Find your rhythm
        if norm(w[0]) in ("and", "then", "but", "or") or (c and re.search(r"[,.;:!?]$", c[-1][0])):
            t = clean(" ".join(z[0] for z in c)).rstrip(".,;:!?"); t = re.sub(r"\s+(beforehand|if needed|if you need( to)?|first|every time)$", "", t); t = re.sub(r"\b(the|a|an)\s+", "", t) if len(t) > 18 else t
            if c and norm(c[0][0]) in DO and 1 < len(t.split()) and len(t) <= 30 and (not it or c[0][1] - it[-1]["at"] > .7): it.append(dict(text=cap(t), at=round(max(brk, c[0][1] - .1), 2)))
            c = []
        if norm(w[0]) not in ("and", "then", "but", "or"): c.append(w)
    it = it[:3]
    if len(it) >= 2: add("list", brk, img=DISC(p.get("spotlightDisc", "SWIM")), items=it, titleAt=brk, plateAt=brk, presenter=host("loop"))
    else: add("talk", brk, img=DISC(p.get("spotlightDisc", "SWIM")), titleAt=brk, plateAt=brk, presenter=host("loop"), pipFrom=round(brk + (s1 - brk) * .4, 2))
cur = {"USD": "$", "MXN": "MX$", "EUR": "€", "GBP": "£", "AUD": "A$", "CAD": "C$", "NZD": "NZ$", "BRL": "R$"}.get(p.get("currency"), f"{p.get('currency') or ''} "); lo, hi = float(p.get("costLow") or 0), float(p.get("costHigh") or 0)
for k, sid in enumerate(ids):
    s0, s1, ws = cuts[k], cuts[k + 1], SEG[sid]
    if sid == "spotlight": spotlight(ws, s0, s1)
    elif sid == "fit": f = int(p.get("beginnerFit") or 0); add("number", s0, img=pic("date"), cut=low_host("amused"), band="top", text=f"{f}/5", value=f, unit="beginner fit", titleAt=at(ws, lambda w: num(w[0]) == f, s0 + .4), plateAt=s0 + .9)
    elif sid == "cost" and hi:
        N = [w[1] for w in ws if num(w[0]) in (lo, hi)] + [s0 + .4, s0 + 1.2]; a, b = (N[0], N[1]) if N[1] > N[0] else (s0 + .4, s0 + 1.2)
        add("split", s0, img=pic("bike"), topImg=pic("bike"), botImg=pic("gear"), top=0, bottom=0, topTitle=f"{cur}{fmt(lo)}", topPlate="on a budget", topAt=a, topPlateAt=a + .3, bottomTitle=f"{cur}{fmt(hi)}", bottomPlate="all in", bottomAt=b, bottomPlateAt=b + .3, topY=500, bottomY=560, titleAt=a, plateAt=a)
    elif sid == "check":
        un = [clean(x) for x in p.get("unverified") or []]; it = timed(un, ws, s0, s1)
        if it: add("list", s0, img=DISC(p.get("spotlightDisc", "SWIM")), items=[dict(text=f"Check {x['text'][0].lower()}{x['text'][1:]}" if len(x["text"]) < 20 else x["text"], at=x["at"]) for x in it], titleAt=s0, plateAt=s0, presenter=host("loop"))
        else: add("talk", s0, img=water, titleAt=s0, plateAt=s0, title="Check first", presenter=host("intrigued"))
    elif sid == "cta":
        SS = sentences(ws); z = SS[-1]; c0 = s0
        if len(SS) > 1 and z[0][1] - s0 > 1.1:
            head = [w for s in SS[:-1] for w in s]; co, cs = at(head, lambda w: norm(w[0]) == "course", None), at(head, lambda w: norm(w[0]).startswith("cost"), None); c0 = z[0][1]
            if co and cs and abs(co - cs) > .25: a, b = min(co, cs), max(co, cs); add("split", s0, img=pic("bike"), topImg=pic("bike"), botImg=pic("gear"), top=0, bottom=0, topTitle="Course", topPlate=" · ".join(short(l) for l in LEGS), topAt=min(co, a + .1), topPlateAt=co + .1, bottomTitle="Costs", bottomPlate=f"{cur}{fmt(lo)} to {cur}{fmt(hi)}" if hi else "in the brief", bottomAt=min(cs - .1, s0 + .5), bottomPlateAt=min(cs + .1, s0 + .7), topY=500, bottomY=560, titleAt=s0, plateAt=s0)
            else: c0 = s0
        m = at(z, lambda w: w[0].startswith("triathlon.mx"), T - 2.2)
        add("close", c0, img=card, room=water, title="Full race brief", titleAt=m, plateAt=m + .3, pipTo=round(m - .12, 2), pipY=960, presenter=host("proud"))

# ---------- finish ----------
S.sort(key=lambda s: s["s"]); R = []
for s in S:
    if R and s["s"] - R[-1]["s"] < 1.0 and s["type"] != "close": print("dropped, too short:", s["type"]); continue
    R.append(s)
S = R
for k, s in enumerate(S):
    s["e"] = S[k + 1]["s"] if k + 1 < len(S) else T; s["words"] = [w for w in W if s["s"] - .06 <= w[1] < s["e"] - .06]
    for q in [q for q, v in s.items() if v is None]: del s[q]
    for q in list(s):
        if q.endswith("At"): s[q] = round(min(float(s[q]), s["e"] - .5), 2)
    if s["type"] == "split": s["top"] = s["bottom"] = k
assert len(S) >= 7 and {"talk", "route", "close"} <= {s["type"] for s in S}, "too few scenes"
json.dump(dict(total=T, scenes=S, vo="vo.mp3", bed="bf/bed.wav"), open("brief-flow-props.json", "w"), ensure_ascii=False)
json.dump(dict(scene={**S[0], "title": " ", "plate": "", "words": [], "hook": False, "pipFrom": None}, line1=l1, line2=l2, band="top"), open("brief-flow-cover.json", "w"), ensure_ascii=False)
b = sorted({round(v, 2) for s in S for q, v in s.items() if q in ("titleAt", "plateAt", "topAt", "topPlateAt", "bottomAt", "bottomPlateAt", "pipFrom", "pipTo", "punchAt") and isinstance(v, (int, float)) and v > .3 and not (s["type"] == "list" and q != "x")} | {x["at"] for s in S for x in s.get("items", [])})
open("brief-flow-beats.txt", "w").write("\n".join(map(str, b)))
open("brief-flow.env", "w").write(f'BF_FRAMES={round(T * FPS)}\nBF_CUTS="{",".join(str(round((s["s"] - .1) * FPS)) for s in S[1:])}"\n')
for s in S: print(f"{s['s']:6.2f} {s['type']:7}", s.get("title") or s.get("place") or s.get("text") or s.get("value") or s.get("topTitle") or [x["text"] for x in s.get("items", [])], "|", s.get("plate") or s.get("unit") or "", "|", " ".join(w[0] for w in s["words"]))
