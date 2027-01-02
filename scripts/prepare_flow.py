#!/usr/bin/env python3
"""Build the FLOW version of a story reel: flow-props.json + public/flow/* from the render-story payload.

Payload = client_payload from the GitHub event file (locally: env CP). Needs payload.opts.plan (scene plan JSON from the Make SCENE DIRECTOR) and
payload.opts.beats (numbered narration lines). Every bad or missing scene falls back to a plain photo shot,
so a weak plan gives a simpler reel, never a broken one.
usage: prepare_flow.py [workdir with local test files]
"""
import difflib, json, os, re, subprocess, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

FPS, OUT = 30, "public/flow"
os.makedirs(OUT, exist_ok=True)
ev = json.load(open(os.environ["GITHUB_EVENT_PATH"])) if os.environ.get("GITHUB_EVENT_PATH") else {}  # not from env: GitHub prints env values in the public log
p = ev.get("client_payload") or (ev.get("inputs") or {}).get("payload") or os.environ.get("CP") or os.environ["WD"]
if isinstance(p, str): p = json.loads(p)
if isinstance(p, str): p = json.loads(p)
opts = p.get("opts") or {}
BRAND = [(r"\biron\s?man\b", "the race"), (r"\b70\.?3\b", "half distance"), (r"\b140\.?6\b", "full distance"), (r"\bT100\b", "the race")]


def url(v):
    v = str(v or "").strip()
    return v if re.match(r"https?://", v) or not v else f"https://drive.google.com/uc?id={v}&export=download"


def get(u, dest, least=5000):
    if os.path.exists(dest) and os.path.getsize(dest) >= least: return True
    for _ in range(3):
        try:
            data = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=90).read()
            if len(data) >= least:
                open(dest, "wb").write(data); return True
        except Exception as e: print("retry", dest, e)
    return False


def clean(s, n):
    s = re.sub(r"\s+", " ", str(s or "")).strip().strip("\"'")
    for a, b in BRAND: s = re.sub(a, b, s, flags=re.I)
    s = s.rstrip(".,;:")
    if len(s) <= n: return s
    cut = s[: n + 1].rsplit(" ", 1)[0]  # whole words only
    return cut if len(cut) <= n else ""


rows = re.findall(r"^([^|\n]*)\|([^|\n]*)\|([^|\n]*)\|([^|\n]*)\|~\w+~\s*$", str(p.get("shots") or ""), re.M)
N = len(rows)
if N < 3: sys.exit(f"only {N} shots")
clips = [c.strip() for c in str(p.get("clips") or "").split("|")] + [""] * N
# a clip belongs to one shot: when clips fail, Make fills the gap with a neighbour's clip. Never play that, the shot has its own picture.
for u in {c for c in clips if c and clips.count(c) > 1}:
    own = [i for i in range(N) if len(rows[i][0].strip()) > 8 and rows[i][0].strip().replace("wan_", "") in u]
    for i in range(N):
        if clips[i] == u and i not in own: clips[i] = ""
    print(f"borrowed clip dropped, kept for shot {[i + 1 for i in own] or 'none'}")
talks = [c.strip() for c in str(p.get("talks") or "").split("|")] + [""] * 5
keys = [int(k) for k in str(p.get("keys") or "").split(",") if k.strip().isdigit()]
talk_for = {k: talks[j] for j, k in enumerate(keys) if talks[j].startswith("http")}
beats = {int(a): b.strip() for a, b in re.findall(r"^(\d+)\.\s*\[[^\]]*\]\s*(.*?)\s*(?:\(voice speed[^)]*\))?\s*$", str(opts.get("beats") or ""), re.M)}
plan, cover_in = opts.get("plan"), ""
if isinstance(plan, str):
    plan, _, cover_in = plan.partition("#COVER#")  # Make 5009504 COVER HOOK adds: #COVER# line 1 | line 2
    m = re.search(r"\{.*\}", plan, re.S); plan = json.loads(m.group(0)) if m else {}
scenes_in = {}
for k, s in enumerate((plan or {}).get("scenes") or []):
    if isinstance(s, dict): scenes_in[int(s.get("shot") or k + 1)] = s
if not scenes_in: sys.exit("no scene plan")
CALM = bool((plan or {}).get("calm"))  # illness, injury, grief, danger: slower, no cue on the opening picture
# Second pass only: what the final reviewer (scripts/review_flow.py) saw in the finished reel.
FIX = json.load(open("flow-fixes.json")) if os.path.exists("flow-fixes.json") else {}
SMALL = set("a an the of for in on at to is not no never without but and or only still your you who what why how with from".split())
def apply_fixes():
    n = lambda z: re.sub(r"[^a-z0-9]", "", str(z).lower())
    for f in FIX.get("fixes") or []:
        i = int(f.get("shot") or 0); q = scenes_in.get(i)
        if q is None or not isinstance(f.get("set"), dict): continue
        said = {n(z) for w in (beats.get(i) or "").split() for z in [w] + w.split("-")} | {n(z).removesuffix("s") for z in (beats.get(i) or "").split()}
        new = {}
        for k, v in f["set"].items():
            if k == "type" and v == "photo" and f["set"].get("title"): new[k] = v
            if k in ("title", "plate", "top_title", "top_plate", "bottom_title", "bottom_plate"):
                v = re.sub(r"\s+", " ", str(v or "")).strip(); ws = [n(z) for z in re.split(r"[\s-]+", v) if n(z)]
                if all(z in said or z.removesuffix("s") in said or z in SMALL for z in ws) and len(v) <= (20 if "plate" in k else 14) and not any(re.search(x, v, re.I) for x, _ in BRAND): new[k] = v
                else: print(f"   {i}: reviewer's {k} '{v}' refused (not in the line, too long or a race brand)")
            if k in ("title_word", "plate_word", "top_word", "bottom_word", "top_plate_word", "bottom_plate_word"): new[k] = str(v or "")
        if any(k in f["set"] and k not in new for k in ("title", "plate", "top_title", "top_plate", "bottom_title", "bottom_plate")): continue  # half a phrase is worse than the old one
        q.update(new); print(f"   {i}: reviewer fix {new} ({str(f.get('problem') or '')[:90]})")
apply_fixes()


def hook_lines():
    """Hook for the Instagram cover and the opening: two short lines from the COVER HOOK step in Make. -> (line1, line2, True), or the grid title and False."""
    a, b = (re.sub(r"\s+", " ", x).strip().strip("\"'").rstrip(".,;:") for x in (cover_in.strip().split("\n")[0] + "|").split("|")[:2])
    ws = (a + " " + b).split(); said = " ".join(beats.values()).lower()
    why = ("missing" if not (a and b) else "too long" if len(a) > 17 or len(b) > 19 or not 3 <= len(ws) <= 7 else
           "race brand" if any(re.search(x, a + " " + b, re.I) for x, _ in BRAND) else
           "number not in the story" if any(re.sub(r"\D", "", w) not in re.sub(r"(?<=\d)[,:.](?=\d)", "", said) for w in ws if re.search(r"\d", w)) else "")
    if not why: return a, b, True
    print("cover hook not used:", why, "|", a, "|", b)
    w = re.sub(r"\s+", " ", str(p.get("title") or "")).strip()
    for x, y in BRAND: w = re.sub(x, y, w, flags=re.I)
    w = w.split()[:6]; k = min(range(1, len(w)), key=lambda k: abs(len(" ".join(w[:k])) - len(" ".join(w[k:])))) if len(w) > 1 else len(w)
    return " ".join(w[:k]), " ".join(w[k:]), False
HOOK1, HOOK2, HOOK_OK = hook_lines()

# ---------- pictures ----------
def still(i):
    """9:16 picture; None = missing, True = wide original that needs a crop on its subject"""
    if not get(url(rows[i][1]), f"{OUT}/raw{i}"): return None
    im = ImageOps.exif_transpose(Image.open(f"{OUT}/raw{i}")).convert("RGB")
    ImageOps.fit(im, (1080, 1920), Image.LANCZOS, centering=(0.5, 0.5)).save(f"{OUT}/s{i}.jpg", quality=92); return im.width / im.height > 0.75
with ThreadPoolExecutor(6) as ex: wide = list(ex.map(still, range(N)))
# Real athlete photos chosen by Francisco (sheet "Athlete photos"): only where the line names that athlete. Any problem = the reel goes on without them.
sys.path.insert(0, "scripts")
PHOTO, credits = {}, []
try:
    import athlete_photos
    PHOTO, credits = athlete_photos.choose(opts.get("photos"), beats, {k: str(q.get("type") or "photo").lower().strip() for k, q in scenes_in.items()}, N, CALM, OUT)
    for i, src in PHOTO.items():
        ImageOps.exif_transpose(Image.open(src)).convert("RGB").save(f"{OUT}/raw{i}", "JPEG", quality=95)
        im = Image.open(f"{OUT}/raw{i}"); ImageOps.fit(im, (1080, 1920), Image.LANCZOS, centering=(0.5, 0.5)).save(f"{OUT}/s{i}.jpg", quality=92)
        wide[i] = im.width / im.height > 0.75; clips[i] = ""  # a real person is never animated
except Exception as e: print("athlete photos skipped:", str(e)[:200])
open("photo-credits.txt", "w").write(" | ".join(credits))
ok = [w is not None for w in wide]
for i in range(N):
    if not ok[i]:
        j = next((k for k in list(range(i - 1, -1, -1)) + list(range(i + 1, N)) if ok[k]), None)
        if j is None: sys.exit("no pictures")
        Image.open(f"{OUT}/s{j}.jpg").save(f"{OUT}/s{i}.jpg")

# ---------- voice, words, timeline ----------
from faster_whisper import WhisperModel
wm = WhisperModel("small", device="cpu", compute_type="int8")
UNITS = {w: n for n, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split())}
TENS = {w: 10 * (n + 2) for n, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split())}


def digits(ws):
    """merge spoken numbers of 11 and up into digits: thirty five -> 35, twenty twenty-seven -> 2027"""
    res, i = [], 0
    key = lambda w: re.sub(r"[^a-z\-]", "", w.lower())
    val = lambda k: UNITS.get(k, TENS.get(k, TENS[k.split("-")[0]] + UNITS[k.split("-")[1]] if "-" in k and k.split("-")[0] in TENS and k.split("-")[1] in UNITS else None))
    while i < len(ws):
        j, nums = i, []
        while j < len(ws):
            k = key(ws[j][0]); v = val(k)
            if v is None and k not in ("hundred", "thousand", "million") or (k in ("hundred", "thousand", "million") and not nums): break
            nums.append(v if v is not None else k); j += 1
            if re.search(r"[.,;:!?]$", ws[j - 1][0]): break
        if nums:
            if len([x for x in nums if isinstance(x, str)]) == 0 and len(nums) >= 2 and nums[0] in (19, 20) and nums[1] >= 10: total = nums[0] * 100 + sum(nums[1:])
            else:
                total, cur = 0, 0
                for x in nums:
                    if x == "hundred": cur = max(1, cur) * 100
                    elif isinstance(x, str): total += max(1, cur) * {"thousand": 1000, "million": 1000000}[x]; cur = 0
                    else: cur += x
                total += cur
            if total > 10:
                tail = re.search(r"[.,;:!?]*$", ws[j - 1][0]).group(0)
                txt = str(total) if 1900 <= total <= 2100 else f"{total:,}"
                res.append([txt + tail, ws[i][1], ws[j - 1][2]] + [[w[0] for w in ws[i:j]]]); i = j; continue
        res.append(ws[i] + [[ws[i][0]]]); i += 1
    return res


def align(text, heard):
    """times from the voice, spelling from the script"""
    tw = text.split()
    if not tw or not heard: return heard
    n = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())
    a, b = [n(x) for x in tw], [n(x[0]) for x in heard]
    t = [None] * len(tw)
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == "equal":
            for d in range(i2 - i1): t[i1 + d] = heard[j1 + d][1:3]
        elif tag == "replace":
            s, e = heard[j1][1], heard[j2 - 1][2]; w = (e - s) / (i2 - i1)
            for d in range(i2 - i1): t[i1 + d] = [s + d * w, s + (d + 1) * w]
    for i in range(len(t)):
        if t[i] is None:
            pe = t[i - 1][1] if i else heard[0][1]; ne = next((x[0] for x in t[i + 1:] if x), heard[-1][2]); t[i] = [pe, max(pe + 0.05, min(ne, pe + 0.25))]
    return [[w, *x] for w, x in zip(tw, t)]


at, T, parts = 0.0, [], []
for i in range(N):
    raw = f"{OUT}/vo{i}.mp3"
    if not get(url(rows[i][2]), raw, 2000): sys.exit(f"shot {i+1}: no voice")
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", raw, "-f", "s16le", "-ac", "1", "-ar", "16000", "-"], capture_output=True, check=True).stdout
    a = np.frombuffer(pcm, np.int16).astype(np.float32) / 32768
    # spoken end from the signal itself, not only from the transcript
    env = np.abs(a[: len(a) // 160 * 160]).reshape(-1, 160).max(axis=1); loud = np.nonzero(env > 0.012)[0]
    sig_end = (loud[-1] + 1) / 100 if len(loud) else len(a) / 16000
    seg, _ = wm.transcribe(a, word_timestamps=True, beam_size=3, initial_prompt=beats.get(i + 1))
    heard = [[w.word.strip(), w.start, min(w.end, sig_end)] for s in seg for w in (s.words or []) if w.word.strip()]
    if not heard: heard = [["", 0, sig_end]]
    end = min(len(a) / 16000, sig_end + 0.08)
    txt = re.sub(r"triathlon dot m\s?x", "triathlon.mx", beats.get(i + 1) or "", flags=re.I)
    ws = align(txt, heard) if txt else heard
    wav = f"{OUT}/l{i}.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-t", f"{end:.2f}", "-i", raw, "-af", f"afade=t=out:st={max(0,end-0.05):.2f}:d=0.05,apad=pad_dur=0.2", "-ar", "48000", "-ac", "2", wav], check=True)
    d = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", wav]))
    T.append(dict(s=at, e=at + d, end=at + end, words=[[w, round(at + s, 2), round(at + e, 2), src] for w, s, e, src in digits([list(x) for x in ws])]))
    at += d; parts.append(f"file 'l{i}.wav'\n")
open(f"{OUT}/cat.txt", "w").write("".join(parts))
subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-i", f"{OUT}/cat.txt", f"{OUT}/vo.wav"], check=True)
total = round(at + 0.45, 2)


def cue(i, word, frac):
    """time of a spoken word in line i; else that fraction of the line"""
    n = lambda s: re.sub(r"[^a-z0-9]", "", str(s).lower())
    want = n(str(word or "").split(" ")[0]) if word else ""
    L = T[i]
    if want:
        for w in L["words"]:
            if n(w[0]) == want or want in [n(z) for z in w[3]]: return round(w[1], 2)
        near = difflib.get_close_matches(want, [n(w[0]) for w in L["words"]], 1, 0.75)
        if near: return round(next(w[1] for w in L["words"] if n(w[0]) == near[0]), 2)
    return round(L["s"] + frac * (L["end"] - L["s"]), 2)


# ---------- cut-outs ----------
_s = None
def matte(img):
    global _s
    from rembg import new_session, remove
    if _s is None: _s = new_session("isnet-general-use")
    return np.array(remove(img, session=_s, only_mask=True))


_f = {}
def faces(i):
    """face boxes (x0, y0, x1, y1) with hair margin, in the 1080x1920 still"""
    if i not in _f:
        im = cv2.resize(cv2.imread(f"{OUT}/s{i}.jpg"), (540, 960)); d = cv2.FaceDetectorYN.create("scripts/face_yunet.onnx", "", (540, 960), 0.4)
        r = d.detect(im)[1]
        _f[i] = [] if r is None else [(2 * (x - .15 * w), 2 * (y - .25 * h), 2 * (x + 1.15 * w), 2 * (y + 1.12 * h)) for x, y, w, h in r[:, :4] if w * h > 1100]
    return _f[i]


_m = {}
def subject(i, n):
    """Where may a title of n characters stand? -> cut-out (or None), band, centre x, max width, y.
    Best: at the top, behind the cut-out subject, with most letters readable. Else in the free space beside it.
    Else low, in front of the body. Never on a face."""
    if i not in _m: _m[i] = np.clip((matte(Image.open(f"{OUT}/s{i}.jpg")).astype(int) - 40) * 1.3, 0, 255).astype(np.uint8)
    m = _m[i] > 128; F = faces(i); cover = m.mean(); good = 0.03 < cover < 0.8
    def cut():
        if not os.path.exists(f"{OUT}/c{i}.png"): cv2.imwrite(f"{OUT}/c{i}.png", np.dstack([cv2.imread(f"{OUT}/s{i}.jpg"), _m[i]]))
        return f"flow/c{i}.png"
    hit = lambda x0, y0, x1, y1: any(min(x1, f[2]) - max(x0, f[0]) > 40 and min(y1, f[3]) - max(y0, f[1]) > 40 for f in F)
    if not good: return None, "low", 540, 940, int(max(1060, min(1190, max([f[3] for f in F], default=0) + 20)))  # subject unclear: stay off the upper half
    y0, y1 = 300, 620
    col = m[y0:y1 + 40].mean(axis=0) < 0.12  # widest free strip beside the subject
    best, run = (0, 0), 0
    for x in range(60, 1021):
        run = run + 1 if col[x] else 0
        if run > best[0]: best = (run, x)
    spot = ((cut() if good else None), "top", best[1] - best[0] // 2, best[0] - 10, y0)
    if best[0] >= max(560, min(700, n * 66)): return spot  # plenty of room beside the subject
    for cx, w in [(540, 940), (540, 760)]:
        x0, x1 = int(cx - w / 2), int(cx + w / 2); occ = m[y0:y1, x0:x1].mean(axis=0)
        if (occ > 0.5).mean() < 0.2 and good: return cut(), "top", cx, w, y0
        if occ.mean() < 0.06 and not hit(x0, y0, x1, y1): return None, "top", cx, w, y0
    if best[0] >= max(430, min(620, n * 48)): return spot
    fb = max([f[3] for f in F if f[1] < 1300], default=0)
    if fb < 1190: return None, "low", 540, 940, int(max(1060, min(1190, fb + 20)))
    ft = min(f[1] for f in F)
    return (None, "top", 540, 940, 270) if ft > 600 else (None, "none", 540, 940, 1190)


FONT = "node_modules/@fontsource/inter/files/inter-latin-900-normal.woff"
def readable(i, text, size, cx, y, line=0.95):
    """Letter by letter: does the word stay readable once the cut-out subject stands in front of it?"""
    m = cv2.warpAffine((_m[i] > 110).astype(np.uint8), np.float32([[1.08, 0, 540 * -0.08], [0, 1.08, 1536 * -0.08]]), (1080, 1920))  # cut-out at mid zoom
    f, ls = ImageFont.truetype(FONT, int(size)), -size * 0.045
    ws = [f.getlength(c) + ls for c in text]; x, base = cx - sum(ws) / 2, y + size * (line / 2 + 0.364); hid = []
    for c, w in zip(text, ws):
        g = Image.new("L", (1080, 1920)); ImageDraw.Draw(g).text((x, base), c, 255, font=f, anchor="ls"); g = np.array(g) > 128; x += w
        if g.sum(): hid.append(float((m[g] > 0).mean()))
    return not hid or (max(hid) <= 0.34 and sum(h > 0.15 for h in hid) <= max(1, len(hid) // 4))


def place(i, text, kind="photo"):
    """subject() plus the letter test: a word that would lose a letter behind the subject goes in front, low, instead."""
    cut, band, cx, tw, y = subject(i, 6 if kind == "number" else len(text)); F = faces(i)
    low = (None, "low", 540, 940, int(max(1060, min(1190, max([f[3] for f in F], default=0) + 20))))
    if band == "none" or not cut or band != "top": return cut, band, cx, tw, y
    if kind == "number":
        size = min(560, (tw + 40) / (len(re.sub(r"[.,]", "", text)) * 0.6 + len(re.findall(r"[.,]", text)) * 0.28)); yy, line = 330 + (560 - size) * 0.25, 0.9
    else: size = min(350 if kind == "strike" else 230, tw / max(1, len(text) * 0.575)); yy, line = (310 + (350 - size) * 0.3 if kind == "strike" else y), 0.95
    if i not in PHOTO and readable(i, text, size, cx, yy, line): return cut, band, cx, tw, y  # real photo: words stay in front, no cut-out
    print(f"   {i+1}: '{text}' would be hidden, moved to the front")
    if max([f[3] for f in F], default=0) < 1190: return low
    return (None, "top", 540, 940, 270) if min(f[1] for f in F) > 600 else (None, "none", 540, 940, 1190)


NEG = {"not", "no", "never", "without", "cannot", "cant", "dont", "doesnt", "isnt", "wont", "didnt", "arent", "nor"}
def negated(i, text, beside=""):
    """True when the line says NOT this ("instead of fighting", "cannot measure readiness") and the words on screen would claim it"""
    n = lambda z: re.sub(r"[^a-z0-9]", "", str(z).lower()); L = [w for q in T[i]["words"] for w in ([q[0]] if len(q[3]) < 2 else q[3])]
    a, want = [n(w) for w in L], [n(w) for w in str(text).split() if n(w)]
    if not want or NEG & (set(want) | {n(w) for w in str(beside).split()}): return False  # the "no" is on screen too
    k = next((j for j in range(len(a)) if a[j] == want[0]), None)
    if k is None: return False
    for j in range(k - 1, max(-1, k - 6), -1):
        if re.search(r"[.,;:!?]$", L[j]) or a[j] in ("but", "and", "so"): return False
        if a[j] in NEG: return not {"only", "just"} & set(a[j + 1:k])
        if a[j] in ("of", "than") and j and a[j - 1] in ("instead", "rather"): return True
        if a[j] == "than" and j and a[j - 1] == "more": return not re.match(r"\d", a[j + 1] or "x") and a[j + 1] not in UNITS
    return False


# words nobody can picture: never the big word on screen
VAGUE = {"reason", "reasons", "content", "uncertain", "prioritize", "satisfying", "satisfied", "decision", "right", "ending", "stopping", "meaning", "change", "changed", "different"}
QUAL = [("more", "than"), ("less", "than"), ("up", "to"), ("at", "least"), ("under",), ("over",), ("almost",), ("nearly",), ("about",), ("around",), ("only",), ("below",), ("above",)]
def qualifier(i, k):
    """the word(s) right before number k of the line that change what it means: under 2 hours, almost 40 km"""
    a = [re.sub(r"[^a-z]", "", w[0].lower()) for w in T[i]["words"]]
    return next((" ".join(q) for q in QUAL if k >= len(q) and tuple(a[k - len(q):k]) == q), "")


def recrop(i):
    """wide photo (usually the article's own): crop on the subject, not on the middle"""
    im = ImageOps.exif_transpose(Image.open(f"{OUT}/raw{i}")).convert("RGB"); m = matte(im) > 128
    if m.mean() < 0.02: return
    need = im.height * 9 / 16; col = np.concatenate([[0], np.cumsum(m.sum(axis=0))]); span = im.width - int(need)
    if span <= 0: return
    best = max(range(0, span + 1, 4), key=lambda x: (col[min(im.width, x + int(need))] - col[x]) - 0.0002 * col[-1] * abs(x + need / 2 - (col[:-1].searchsorted(col[-1] / 2))) / 10)
    im.crop((best, 0, best + int(need), im.height)).resize((1080, 1920), Image.LANCZOS).save(f"{OUT}/s{i}.jpg", quality=92)


def presenter(src, name):
    d = f"{OUT}/{name}"
    if os.path.exists(f"{d}/n"): return dict(dir=f"flow/{name}", n=int(open(f"{d}/n").read()))
    os.makedirs(d, exist_ok=True); c = cv2.VideoCapture(src); step = (c.get(cv2.CAP_PROP_FPS) or 24) / 24; F, k = [], 0
    while True:
        okf, f = c.read()
        if not okf: break
        if k >= len(F) * step - 0.01: F.append(f)
        k += 1
    if len(F) < 12: return None
    if F[0].shape[1] >= F[0].shape[0]: return None  # square loops are too tight for a full-body cut-out
    key = sorted(set(list(range(0, len(F), 4)) + [len(F) - 1])); A = {i: matte(Image.fromarray(F[i][:, :, ::-1])) for i in key}
    for i, f in enumerate(F):
        a, b = max(x for x in key if x <= i), min(x for x in key if x >= i)
        m = A[a] if a == b else cv2.addWeighted(A[a], 1 - (i - a) / (b - a), A[b], (i - a) / (b - a), 0)
        cv2.imwrite(f"{d}/{i:03d}.webp", np.dstack([f, cv2.erode(m, np.ones((3, 3), np.uint8))]), [cv2.IMWRITE_WEBP_QUALITY, 88])
    open(f"{d}/n", "w").write(str(len(F))); return dict(dir=f"flow/{name}", n=len(F))


def head(d, n):
    """top of the head and chin of the cut-out presenter (y in the 1920 frame), so words can stay clear of it"""
    tops, chins = [], []
    for k in range(0, n, max(1, n // 8)):
        a = cv2.imread(f"public/{d}/{k:03d}.webp", cv2.IMREAD_UNCHANGED); a = cv2.resize(a[:, :, 3], (270, 480)) > 128
        w = a.sum(axis=1); ys = np.nonzero(w > 12)[0]
        if not len(ys): continue
        t0 = ys[0]; pk = t0 + int(np.argmax(w[t0:t0 + 110])); after = w[pk:pk + 110]; dip = pk + int(np.argmin(after)) if len(after) else t0 + 190
        tops.append(t0 * 4); chins.append(dip * 4 if w[dip] < 0.75 * w[pk] else (t0 + 190) * 4)
    return (int(min(tops)), int(np.median(chins))) if tops else (200, 1000)


def num(v):
    try: return float(re.sub(r"[^0-9.\-]", "", str(v)))
    except ValueError: return None


ORD = {w: n + 1 for n, w in enumerate("first second third fourth fifth sixth seventh eighth ninth tenth".split())}
def clock(i, text):
    """a time such as 7:47:27 or 2:40, only when the line says every part of it, in order"""
    text = str(text or "").strip()
    if not re.fullmatch(r"\d{1,2}(:\d{2}){1,2}", text): return None
    said = []
    for w in T[i]["words"]:
        for z in re.split(r"[\s-]+", w[0].lower()):
            z = re.sub(r"[^a-z0-9]", "", z)
            if z.isdigit() or z in UNITS or z in TENS: said.append((int(z) if z.isdigit() else UNITS.get(z, TENS.get(z)), w[1]))
    want, at0, k = [int(x) for x in text.split(":")], None, 0
    for v, tm in said:
        if k < len(want) and v == want[k]: at0 = tm if k == 0 else at0; k += 1
        elif k < len(want): k, at0 = (1, tm) if v == want[0] else (0, None)
    return at0 if k == len(want) else None


def spoken_numbers(i): return [float(ORD[z]) for w in T[i]["words"] for z in [re.sub(r"[^a-z]", "", w[0].lower())] if z in ORD] + [float(re.sub(r"[^0-9.]", "", w[0]).strip(".") or -1) for w in T[i]["words"] if re.search(r"\d", w[0])] + [float(UNITS[z]) for w in T[i]["words"] for z in [re.sub(r"[^a-z]", "", w[0].lower())] if z in UNITS]


# ---------- scenes ----------
for i in range(N):
    if wide[i]: recrop(i)
for f in FIX.get("fixes") or []:  # picture does not fit the sentence: borrow a better one, never the one right before or after
    i, k = int(f.get("shot") or 0) - 1, int(f.get("picture") or 0) - 1
    if 0 < i < N and 0 <= k < N and abs(i - k) >= 2 and i not in PHOTO and k not in PHOTO and str(scenes_in.get(i + 1, {}).get("type") or "photo") in ("photo", "number", "strike"): open(f"{OUT}/s{i}.jpg", "wb").write(open(f"{OUT}/s{k}.jpg", "rb").read()); clips[i] = ""; _f.pop(i, None); _m.pop(i, None); os.path.exists(f"{OUT}/c{i}.png") and os.remove(f"{OUT}/c{i}.png"); print(f"   {i+1}: reviewer: picture {k+1} instead")
S, pops, PRES = [], [], {"talk", "compare", "list", "close"}


def shown(k):
    """picture numbers clearly visible in finished scene k"""
    if k < 0: return set()
    s = S[k]
    return {s["top"], s["bottom"]} if s["type"] == "split" else {s["left"], k - 1} if s["type"] == "compare" else set() if s["type"] in ("talk", "list", "close", "map") else {k}


def word_near(i, t, lo, hi):
    """start of the spoken word nearest to t, inside [lo, hi]"""
    c = [w[1] for w in T[i]["words"] if lo <= w[1] <= hi]
    return round(min(c, key=lambda x: abs(x - t)), 2) if c else None


def change(i, ty, sc):
    """second look inside one line, on a spoken word: nothing stays the same for more than about 3 s"""
    s, e = T[i]["s"], T[i]["end"]; r = {}
    if ty == "number":  # the line also says a full time (seven hours, forty-seven minutes, twenty-seven seconds): it takes over when spoken
        W_ = T[i]["words"]; n = lambda z: re.sub(r"[^a-z0-9]", "", z.lower()); u = {n(w[0]): k for k, w in enumerate(W_)}
        val = lambda k: int(n(W_[k][0])) if n(W_[k][0]).isdigit() else UNITS.get(n(W_[k][0]))
        if all(x in u for x in ("hours", "minutes", "seconds")) and 0 < u["hours"] < u["minutes"] < u["seconds"]:
            h, m, x = (val(u[z] - 1) for z in ("hours", "minutes", "seconds"))
            if None not in (h, m, x) and sc.get("text") != f"{h}:{m:02d}:{x:02d}" and W_[u["hours"] - 1][1] > sc["titleAt"] + 0.9:
                r["text2"], r["text2At"] = f"{h}:{m:02d}:{x:02d}", W_[u["hours"] - 1][1]
                r["plate2"] = "finish time" if any(z.startswith("finish") for z in u) else ""
    if ty in ("photo", "number") and e - s > 2.8 and "text2At" not in r:
        a = max(sc["titleAt"], sc["plateAt"] if sc["plate"] else 0) if (sc["title"] or sc["plate"]) else 0
        r["punchAt"] = word_near(i, a if s + 1.5 < a < e - 1.1 else s + 0.52 * (e - s), s + 1.3, e - 0.9)
        F = faces(i)
        if F: r["fx"], r["fy"] = int((F[0][0] + F[0][2]) / 2), int((F[0][1] + F[0][3]) / 2)
        else:
            subject(i, 6); ys, xs = np.nonzero(_m[i] > 128)
            r["fx"], r["fy"] = (int(np.median(xs)), int(np.median(ys))) if 0.01 < len(xs) / _m[i].size < 0.8 else (540, 960)
    if ty == "talk" and e - s > 3.2:
        r["pipFrom"] = word_near(i, sc["plateAt"] if sc["plate"] and s + 1.9 < sc["plateAt"] < e - 1.2 else s + 0.55 * (e - s), s + 1.8, e - 1.2)
    if ty == "close" and sc["titleAt"] - s > 2.4: r["pipTo"] = round(sc["titleAt"] - 0.55, 2)
    if ty == "split":
        b = sc["bottomAt"]; W_ = T[i]["words"]
        c = [W_[k][1] for k in range(1, len(W_)) if re.search(r"[,;:.]$", W_[k - 1][0]) and sc["topAt"] + 0.5 < W_[k][1] <= b + 0.05]
        x = c[-1] if c else b - 0.25
        r["splitAt"] = round(x, 2) if x - s > 1.3 else round(s, 2)
        sc["bottomAt"] = round(max(b, r["splitAt"] + 0.25), 2); sc["bottomPlateAt"] = round(max(sc["bottomPlateAt"], sc["bottomAt"] + 0.2), 2)
    return {k: v for k, v in r.items() if v is not None}


for i in range(N):
    q, L = scenes_in.get(i + 1, {}), T[i]
    ty = str(q.get("type") or "photo").lower().strip(); why = ""
    if ty not in {"photo", "number", "strike", "route", "map", "compare", "split", "list", "talk", "chat", "close"}: ty = "photo"
    sc = dict(s=round(L["s"], 2), e=round(L["e"], 2), words=[w[:3] for w in L["words"]], img=f"flow/s{i}.jpg",
              title=clean(q.get("title"), 14), titleAt=cue(i, q.get("title_word"), 0.2), plate=clean(q.get("plate"), 20), plateAt=cue(i, q.get("plate_word"), 0.55))
    n = q.get("number") if isinstance(q.get("number"), dict) else {}
    v = num(n.get("value")) if n.get("value") not in (None, "", 0) else None
    if v is not None and str(n.get("suffix") or "") not in ("st", "nd", "rd", "th") and v <= 10 and v not in spoken_numbers(i)[len([1 for w in L["words"] if re.sub(r"[^a-z]", "", w[0].lower()) in ORD]):]: v = None  # "second" is a place, not a 2
    if v is not None and not any(abs(v - x) < 0.01 for x in spoken_numbers(i)): v = None  # never show a number the voice does not say
    ck = clock(i, n.get("text")) if ty == "number" else None
    if ck: v = 1.5; sc["text"] = str(n["text"]).strip()
    if ty == "number" and v == 1:  # a huge "1" says nothing: use the words
        ty, why, v = "photo", "one is a word", None; sc["title"] = sc["title"] or clean("one " + str(n.get("unit") or ""), 14)
    for a in ("title", "plate"):
        if ty != "strike" and sc[a] and negated(i, sc[a], sc["plate" if a == "title" else "title"]): print(f"   {i+1}: '{sc[a]}' dropped, the voice says NOT this"); sc[a] = ""
    if not sc["title"] and sc["plate"] and ty in ("photo", "talk") and len(sc["plate"]) <= 14: sc["title"], sc["titleAt"], sc["plate"] = sc["plate"], sc["plateAt"], ""
    if ty in ("photo", "talk") and sc["title"].lower() in VAGUE: print(f"   {i+1}: '{sc['title']}' is too vague for a title"); sc["title"], sc["titleAt"], sc["plate"] = sc["plate"] if len(sc["plate"]) <= 14 and sc["plate"].lower() not in VAGUE else "", sc["plateAt"], ""
    pres = None
    if ty in PRES:
        if i + 1 in talk_for and get(talk_for[i + 1], f"{OUT}/talk{i}.mp4", 50000): pres = presenter(f"{OUT}/talk{i}.mp4", f"p{i}"); pres and pres.update(synced=True)
        if pres is None:  # no lip-synced clip for this line: no silent face, show the picture
            why = "no talking clip"; ty = "photo"
    if ty == "number" and v is None: ty, why = "photo", "number not in the line"
    if ty == "strike" and not (sc["title"] and sc["plate"]): ty, why = "photo", "strike without words"
    if ty == "strike": sc["title"] = sc["title"].upper(); sc["titleAt"] = round(max(L["s"] + 0.1, min(sc["titleAt"], sc["plateAt"] - 0.45)), 2)
    if ty == "route" and (i == 0 or not q.get("done") or (v is None and not sc["title"])): ty, why = "photo", "route incomplete"
    if ty == "chat" and (i == 0 or not q.get("message")): ty, why = "photo", "chat incomplete"
    if ty == "compare" and i < 2: ty, why = "talk", "compare too early"
    if ty in ("number", "route") and v is not None:
        sc.update(value=v, decimals=0 if v == int(v) else 1, prefix=clean(n.get("prefix"), 2), suffix=clean(n.get("suffix"), 2), unit=clean(n.get("unit"), 9))
        k = next((k for k, w in enumerate(L["words"]) if (re.search(r"\d", w[0]) and abs(float(re.sub(r"[^0-9.]", "", w[0]).strip(".") or -1) - v) < 0.01) or UNITS.get(re.sub(r"[^a-z]", "", w[0].lower())) == v), None)
        if ck: sc["titleAt"] = ck; sc["qual"] = clean(n.get("prefix"), 8) if clean(n.get("prefix"), 8).lower() in ("under", "over") else ""; sc["prefix"] = sc["suffix"] = ""
        if k is None and not ck: k = next((k for k, w in enumerate(L["words"]) if ORD.get(re.sub(r"[^a-z]", "", w[0].lower())) == v), None)
        if k is not None: sc["titleAt"] = L["words"][k][1]; sc["qual"] = qualifier(i, k)
    if ty == "route": sc["steps"] = [clean(x, 16) for x in q["done"] if clean(x, 16)][:3]
    if ty == "map":
        la, lo = num(q.get("lat")), num(q.get("lon")); town = clean(q.get("place"), 16); country = clean(q.get("country"), 18)
        r = subprocess.run(["node", "scripts/check-map.mjs", str(lo), str(la), str(q.get("country") or "")], capture_output=True, text=True).stdout.strip()
        said = " ".join(w[0] for w in L["words"]).lower()
        if town and r and town.lower().split()[0] in said:
            sc.update(place=town, country=clean(q.get("label"), 18) or country, lon=lo, lat=la, countryId=r); sc["titleAt"] = cue(i, town, 0.3); sc["plateAt"] = cue(i, country, 0) if country.lower().split()[0] in said else round(sc["titleAt"] + 0.45, 2)
        else: ty, why = "photo", f"map not confirmed ({town}, {q.get('country')})"
    if ty == "compare":
        l = int(num(q.get("left_shot")) or 1) - 1
        sc.update(left=l if 0 <= l < i - 1 else 0, leftTag=clean(q.get("left_tag"), 16), leftAt=cue(i, q.get("left_word"), 0.25), rightTag=clean(q.get("right_tag"), 16), rightAt=cue(i, q.get("right_word"), 0.65))
    if ty == "split":
        g = lambda k: min(N - 1, max(0, int(num(q.get(k)) or i + 1) - 1))
        sc.update(top=g("top_shot"), bottom=g("bottom_shot"), topTitle=clean(q.get("top_title"), 14), topAt=cue(i, q.get("top_word"), 0.1), topPlate=clean(q.get("top_plate"), 18), topPlateAt=cue(i, q.get("top_plate_word"), 0.3),
                  bottomTitle=clean(q.get("bottom_title"), 14), bottomAt=cue(i, q.get("bottom_word"), 0.55), bottomPlate=clean(q.get("bottom_plate"), 18), bottomPlateAt=cue(i, q.get("bottom_plate_word"), 0.8))
        if sc["top"] == sc["bottom"]: sc["top"] = max(0, i - 1) if sc["bottom"] != i - 1 else i
        for h in ("top", "bottom"):  # a label spoken before its word turns the meaning around ("champion / Luis left")
            if sc[h + "Plate"] and sc[h + "PlateAt"] < sc[h + "At"] - 0.05: sc[h + "Plate"] = ""
        if not (sc["topTitle"] and sc["bottomTitle"]): ty, why = "photo", "split incomplete"
        for h in ("top", "bottom"):  # "instead of fighting": cross the word out, a second label would only repeat it
            if negated(i, sc[h + "Title"]): sc[h + "Not"] = True; sc[h + "Plate"] = ""
            elif sc[h + "Plate"] and negated(i, sc[h + "Plate"]): sc[h + "Plate"] = ""
        vague = [h for h in ("top", "bottom") if sc[h + "Title"].lower() in VAGUE]
        if ty == "split" and ({sc["top"], sc["bottom"]} & shown(i - 1) or vague):  # same picture twice in a row, or a half without a real word
            keep = [h for h in ("top", "bottom") if not sc.get(h + "Not") and h not in vague]; ty, why = "photo", "vague word" if vague else "picture was just shown"
            a = keep[0] if keep else None; b = keep[1] if len(keep) > 1 else None
            sc["title"], sc["titleAt"] = (sc[a + "Title"], sc[a + "At"]) if a else ("", sc["titleAt"])
            sc["plate"], sc["plateAt"] = (sc[b + "Title"], sc[b + "At"]) if b else (sc[a + "Plate"], sc[a + "PlateAt"]) if a else ("", sc["plateAt"])
    if ty == "list":
        it = [dict(text=clean(x.get("text"), 18), at=cue(i, x.get("word"), 0.1 + 0.3 * k)) for k, x in enumerate(q.get("items") or []) if isinstance(x, dict) and clean(x.get("text"), 18)][:3]
        sc["items"] = sorted(it, key=lambda x: x["at"])
        if len(it) < 2: ty, why = "talk", "list too short"
    if ty == "chat":
        se = L["s"] + 0.55 * (L["end"] - L["s"]); sc.update(message=clean(q.get("message"), 34), reply=clean(q.get("reply"), 32), sendAt=round(se, 2), replyAt=round(min(se + 0.75, L["end"] - 0.6), 2))
    if ty == "close": sc["titleAt"] = cue(i, "triathlon.mx", 0.6)
    if i == 0:  # hook: all words on screen at once, the same words as on the cover
        sc["titleAt"] = min(sc["titleAt"], 0.35); sc["plateAt"] = min(sc["plateAt"], 1.0)
        if HOOK_OK and ty in ("photo", "talk"): sc["title"], sc["plate"], sc["titleAt"], sc["plateAt"] = HOOK1, HOOK2, -0.6, 0.45; sc["hook"] = True  # line 1 is already there in frame 0 (TikTok cover)
    if ty != "close" and pres is None and why == "no talking clip" and not sc["title"]: sc["title"] = ""
    if ty in ("photo", "number", "strike"):
        if sc["title"] or ty == "number":
            cut, band, cx, tw, ty0 = place(i, sc["text"] if sc.get("text") else f"{sc.get('prefix') or ''}{sc.get('value', 0):,.{sc.get('decimals') or 0}f}{sc.get('suffix') or ''}" if ty == "number" else sc["title"], ty)
            if i == 0 and HOOK_OK and ty == "photo" and tw < 760 and max([f[3] for f in faces(0)], default=0) < 1190: cut, band, cx, tw, ty0 = None, "low", 540, 940, int(max(1100, max([f[3] for f in faces(0)], default=0) + 20))  # a narrow strip makes the hook too small
            sc.update(band="low" if band == "none" else band, tx=cx, tw=tw, ty=ty0)
            if cut: sc["cut"] = cut
            if band == "none" and ty == "photo": sc["title"] = ""  # a face fills the frame: words only in the plate below it
        if ty == "photo" and not sc.get("cut") and clips[i].startswith("http") and get(clips[i], f"{OUT}/k{i}.mp4", 50000): sc["clip"] = f"flow/k{i}.mp4"
    if ty in PRES:
        sc["presenter"] = pres; pres["top"], pres["chin"] = head(pres["dir"], pres["n"])
        F = faces(i); sc["low"] = any(f[1] < 640 and f[3] > 280 for f in F)  # a face where the words would go: put them low
    sc.update(change(i, ty, sc))
    if ty == "split":
        for k, n in (("top", "topY"), ("bottom", "bottomY")):
            F = faces(sc[k]); c = (F[0][1] + F[0][3]) / 2 if F else 800; sc[n] = int(min(960, max(0, c - 250)))
    if sc["title"] and sc["plate"] and sc["plateAt"] < sc["titleAt"] and ty in ("photo", "talk"):  # first spoken words go on top
        if len(sc["plate"]) <= (13 if ty == "photo" else 11): sc["title"], sc["plate"], sc["titleAt"], sc["plateAt"] = sc["plate"], sc["title"], sc["plateAt"], sc["titleAt"]
        else: sc["plateAt"] = round(sc["titleAt"] + 0.3, 2)
    sc["type"] = ty; sc = {k: v for k, v in sc.items() if v not in (None, "")}
    S.append(sc)
    if ty == "photo" or ty in ("number", "strike", "route", "talk"): pops += [sc["titleAt"]] * bool(sc.get("title") or sc.get("value")) + [sc["plateAt"]] * bool(sc.get("plate"))
    pops += [sc[k] for k in ("punchAt", "text2At", "pipFrom", "pipTo", "splitAt", "leftAt", "rightAt", "topAt", "topPlateAt", "bottomAt", "bottomPlateAt", "sendAt", "replyAt") if k in sc] + [x["at"] for x in sc.get("items", [])] + ([sc["titleAt"]] if ty in ("map", "close") else [])
    print(f"{i+1:2d} {ty:8s} {'(' + why + ')' if why else '':34s} {sc.get('title','')} | {sc.get('plate','')}")

# ---------- two-second rule: nothing on screen stays the same for longer than 2 seconds ----------
sys.path.insert(0, "scripts")
from flow_hold import hold
pops += hold(S, total, CALM)
c = FIX.get("cue") or {}
if c.get("r") and S[0]["type"] in ("photo", "number", "strike") and not CALM: S[0]["cue"] = dict(x=int(c["x"]), y=int(c["y"]), r=int(min(260, max(70, c["r"])))); pops.append(0.2)

# ---------- Instagram cover: the opening picture with the full hook ----------
z = {k: v for k, v in S[0].items() if k in ("s", "e", "img", "presenter", "low")}; z.update(type="talk" if z.get("presenter") else "photo", words=[], titleAt=99, plateAt=99)
if z["type"] == "talk": band = "low"  # words under the chin
else:
    if 0 not in _m: subject(0, 6)
    F, m = faces(0), _m[0] > 128
    rows = np.flatnonzero(m[:, 80:1000].mean(1) > 0.03)  # head of someone seen from behind: the face check is blind to it
    if len(rows) and not F: F = [(0, rows[0] - 20, 1080, rows[0] + 0.2 * (rows[-1] - rows[0]))]
    cost = {b: m[a:c, 80:1000].mean() + 5 * any(f[1] < c and f[3] > a for f in F) for b, a, c in (("top", 270, 680), ("low", 1120, 1560))}
    band = "low" if cost["low"] + 0.1 < cost["top"] else "top"
json.dump(dict(scene=z, line1=HOOK1, line2=HOOK2, band=band), open("flow-cover.json", "w"), ensure_ascii=False)
hook_t = round(min(S[0]["e"] - 0.4, max(S[0]["titleAt"] if S[0].get("title") or S[0].get("value") else 0, S[0]["plateAt"] if S[0].get("plate") else 0) + 0.7), 2)
print(f"cover: {HOOK1} / {HOOK2} ({band}); all opening words on screen at {hook_t}s")

json.dump(dict(total=total, scenes=S, vo="flow/vo.wav", bed="flow/bed.wav"), open("flow-props.json", "w"), ensure_ascii=False)
cuts = [round((s["s"] + 0.05) * FPS) for s in S[1:]]
open("flow-beats.txt", "w").write("\n".join(f"{x:.2f}" for x in sorted({max(0.05, x) for x in pops})))
env = f"FLOW_FRAMES={round(total*FPS)}\nFLOW_CUTS={','.join(map(str, cuts))}\nHOOK_T={hook_t}\n"
if os.environ.get("GITHUB_ENV"): open(os.environ["GITHUB_ENV"], "a").write(env)
open("flow.env", "w").write(env)
print("types:", ", ".join(sorted({s["type"] for s in S})), "| length", total)
