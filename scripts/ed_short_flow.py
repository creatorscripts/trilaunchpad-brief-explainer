#!/usr/bin/env python3
"""Emprendedor Characters, KAI EDIT. Same payload as ed_short_render.py plus two optional keys:
  title: the character's name, plan: one list per shot of {type, text, word}
         type = big | number | plate | strike | quote | stamp, word = the spoken word it lands on.
What it adds to the plain version: the crop follows the faces, the camera punches in on a spoken word, no plain cuts,
designed words (behind the character when every letter stays readable, never on a face), the spoken word lights up,
a music bed that stops before the punchline, and effects on what is visible.
Every text is checked against what the voice says; what fails the check is left out, the film never stops for it.
usage: ed_short_flow.py ed-payload.json out.mp4   Any crash or failed check = the workflow uses ed_short_render.py."""
import json, os, re, subprocess, sys, unicodedata
import cv2
import numpy as np
import onnxruntime as ort
from PIL import Image, ImageDraw, ImageFont
from ed_short_render import chunks, fetch, probe, run

HERE = os.path.dirname(os.path.abspath(__file__))
W, H, FPS = 1080, 1920, 30
GAP, BEAT, TAIL, TR = 0.12, 0.40, 1.7, 0.30       # pause between lines, pause before the punchline, end, transition
TOP, CAP_Y = 235, 1455                             # apps cover the top 12 % and the bottom 18 %
INK, PAPER, AMBER, TEAL, RED = (23, 18, 41), (255, 250, 240), (255, 197, 49), (18, 140, 148), (226, 58, 46)
WORK = "ed-work"
F = lambda name, size: ImageFont.truetype(f"{HERE}/fonts/{name}.ttf", int(size))
SANS, CAPS, SERIF = "Poppins-Black", "Poppins-Bold", "DMSerifDisplay-Italic"
ease = lambda x: (lambda v: 1 - (1 - v) ** 3)(min(1.0, max(0.0, x)))
smooth = lambda x: (lambda v: v * v * (3 - 2 * v))(min(1.0, max(0.0, x)))
pop = lambda x: 1.0 if x >= 1 else max(0.05, 1 + 2.2 * (x - 1) ** 3 + 1.2 * (x - 1) ** 2)
norm = lambda s: re.sub(r"[^a-z0-9ñ]", "", "".join(c for c in unicodedata.normalize("NFD", str(s).lower().replace("ñ", "\0")) if not unicodedata.combining(c)).replace("\0", "ñ"))

# ---------- spoken Spanish numbers ----------
NUM = dict(zip("cero uno dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince dieciseis diecisiete dieciocho diecinueve veinte veintiuno veintidos veintitres veinticuatro veinticinco veintiseis veintisiete veintiocho veintinueve".split(), range(30)))
NUM.update(un=1, una=1, treinta=30, cuarenta=40, cincuenta=50, sesenta=60, setenta=70, ochenta=80, noventa=90, cien=100, ciento=100, doscientos=200, doscientas=200, trescientos=300, trescientas=300, cuatrocientos=400, cuatrocientas=400, quinientos=500, quinientas=500, seiscientos=600, seiscientas=600, setecientos=700, setecientas=700, ochocientos=800, ochocientas=800, novecientos=900, novecientas=900)


def numbers(words):
    """[(value, index of first word, index of last word)] said in this line"""
    out, i, n = [], 0, [norm(w[0]) for w in words]
    while i < len(n):
        j, total, part, seen = i, 0, 0, False
        while j < len(n):
            if n[j] in NUM: part += NUM[n[j]]; seen = True
            elif n[j].isdigit(): part += int(n[j]); seen = True
            elif n[j] == "mil": total += max(part, 1) * 1000; part = 0; seen = True
            elif n[j] in ("millon", "millones") and seen: total = (total + part) * 1000000; part = 0
            elif n[j] == "y" and seen and j + 1 < len(n) and n[j + 1] in NUM and part % 10 == 0 and part: pass
            else: break
            j += 1
            if re.search(r"[.,;:!?]$", words[j - 1][0]): break
        if seen: out.append((total + part, i, j - 1)); i = j
        else: i += 1
    return out


def check_plan(shots, plan, title):
    """Only words the voice says, numbers it says, at most one giant number, at most 2 per shot."""
    res, giant = [], False
    said = [[norm(w[0]) for w in s["words"]] for s in shots]
    for i, s in enumerate(shots):
        items, ws, nums = [], s["words"], numbers(s["words"])
        raw = plan[i] if i < len(plan) and isinstance(plan[i], list) else []
        if i == 1 and title and all(norm(x) in said[1] for x in title.split()):
            raw = [dict(type="name", text=title, word=title.split()[0])] + [f for f in raw if norm(f.get("text")) not in norm(title) and norm(title) not in norm(f.get("text"))]
        if not giant and not any(re.search(r"\d", str(f.get("text"))) for f in raw if isinstance(f, dict)):  # a price or a big count is always worth showing
            for v, a, b in nums:
                money = b + 1 < len(ws) and norm(ws[b + 1][0]) in ("pesos", "dolares")
                if v >= 100 or money: raw = [dict(type="number", text=("$" if money else "") + f"{v:,}", word=ws[a][0])] + raw; break
        for f in raw[:3]:
            if not isinstance(f, dict) or len(items) == 2: continue
            ty, text = str(f.get("type")), re.sub(r"[^\w\s$%.,:+¿?¡!áéíóúüñÁÉÍÓÚÜÑ…-]", "", str(f.get("text") or "")).strip()
            if ty not in ("big", "number", "plate", "strike", "quote", "stamp", "name") or not 2 <= len(text) <= (34 if ty in ("quote", "name") else 24): continue
            digits = [int(re.sub(r"\D", "", d)) for d in re.findall(r"\d[\d.,]*", text)]
            allowed = said[i] + (sum(said[:i], []) if ty == "strike" else [])
            text = re.sub(r"^([¿¡]*)(\w)", lambda m: m[1] + m[2].upper(), text)
            words = [norm(x) for x in re.sub(r"[$+]?\d[\d.,]*%?", " ", text).split() if norm(x)]
            if any(x not in allowed for x in words) or any(d not in [v for v, _, _ in nums] for d in digits):
                print(f"   {i+1}: '{text}' is not what the voice says, left out"); continue
            if ty == "number" and not digits: continue
            if ty == "number" and giant: ty = "plate"
            giant |= ty == "number"
            k = next((k for k, w in enumerate(said[i]) if w == norm(f.get("word") or "")), None)
            if digits and k is None: k = nums[0][1]
            if k is None: k = next((k for k, w in enumerate(said[i]) if words and w == words[0]), len(ws) // 2)
            if words and not digits and said[i][k] in words:                     # planned on the last word of the phrase: start with its first
                k = next((q for q in range(len(ws)) if said[i][q:q + len(words)] == words), k)
            at = 0.25 if ty == "strike" else max(0.0, ws[k][1] - 0.04)            # the crossed-out boast comes first, then the proof
            items.append(dict(type=ty, text=text, at=at, value=digits[0] if digits else 0))
        items.sort(key=lambda f: f["at"])
        for a, b in zip(items, items[1:]): b["at"] = max(b["at"], a["at"] + 0.9)
        res.append(items)
    return res


# ---------- words as pictures ----------
def lines_of(text, font, size, width, most):
    ws, best = text.split(), None
    for n in range(1, min(most, len(ws)) + 1):
        target, rows, cur = F(font, 100).getlength(text) / n, [], []
        for w in ws:
            if cur and len(rows) < n - 1 and F(font, 100).getlength(" ".join(cur + [w])) > target * 1.12: rows.append(" ".join(cur)); cur = []
            cur.append(w)
        rows.append(" ".join(cur))
        s = min(size, 100 * width / max(F(font, 100).getlength(r) for r in rows))
        if best is None or s > best[1] * 1.15: best = (rows, s)
    return best


def art(ty, text, most=2):
    """RGBA picture of one text element"""
    if ty in ("big", "strike", "number"):
        rows, s = lines_of(text, SANS, 400 if ty == "number" else 190, 930, 1 if ty == "number" else most)
        f, lh = F(SANS, s), s * (0.98 if ty != "number" else 0.92)
        im = Image.new("RGBA", (1040, int(lh * len(rows) + s * 0.35)), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
        for off, col in ((s * 0.045, INK + (255,)), (0, (PAPER if ty == "strike" else AMBER) + (255,))):
            for r, row in enumerate(rows):
                d.text((520, s * 0.86 + r * lh + off), row, font=f, anchor="ms", fill=col, stroke_width=max(4, int(s * 0.05)), stroke_fill=INK + (255,))
        return im
    if ty == "stamp":
        rows, s = lines_of(text.upper(), SANS, 104, 700, 2); f = F(SANS, s); lh = s * 1.05
        w, h = int(max(f.getlength(r) for r in rows) + 90), int(lh * len(rows) + 70)
        im = Image.new("RGBA", (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
        d.rounded_rectangle((4, 4, w - 5, h - 5), 26, fill=PAPER + (255,), outline=RED + (255,), width=13)
        for r, row in enumerate(rows): d.text((w / 2, 35 + lh * (r + 0.5)), row, font=f, anchor="mm", fill=RED + (255,))
        return im.rotate(6, expand=True, resample=Image.BICUBIC)
    col, ink = (PAPER, INK) if ty == "quote" else (AMBER, INK) if ty == "name" else (TEAL, PAPER)
    rows, s = lines_of(("«" + text + "»") if ty == "quote" else text, SERIF, 132 if ty == "name" else 118, 820, 2); f = F(SERIF, s); lh = s * 1.0
    w, h = int(max(f.getlength(r) for r in rows) + 100), int(lh * len(rows) + 62)
    tail = 44 if ty == "quote" else 0
    im = Image.new("RGBA", (w + 14, h + 14 + tail), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.rounded_rectangle((12, 12, w + 11, h + 11), 34, fill=INK + (255,)); d.rounded_rectangle((0, 0, w, h), 34, fill=col + (255,))
    if tail: d.polygon([(w * 0.42, h - 2), (w * 0.56, h - 2), (w * 0.44, h + tail)], fill=col + (255,))
    for r, row in enumerate(rows): d.text((w / 2, 27 + lh * (r + 0.5)), row, font=f, anchor="mm", fill=ink + (255,))
    return im


def paste(dst, im, cx, cy, scale=1.0, alpha=1.0, hide=None):
    """im = float BGRA premultiplied; hide = mask (H, W) 0..1 of what stands in front"""
    if scale != 1.0: im = cv2.resize(im, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR)
    h, w = im.shape[:2]; x, y = int(round(cx - w / 2)), int(round(cy - h / 2))
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if x1 <= x0 or y1 <= y0: return
    s = im[y0 - y:y1 - y, x0 - x:x1 - x] * alpha
    if hide is not None: s = s * (1 - hide[y0:y1, x0:x1, None])
    d = dst[y0:y1, x0:x1]; d[:] = np.clip(d * (1 - s[:, :, 3:]) + s[:, :, :3] * 255, 0, 255).astype(np.uint8)


def ready(im):
    a = np.asarray(im).astype(np.float32) / 255; return np.dstack([a[:, :, 2::-1] * a[:, :, 3:], a[:, :, 3]])


# ---------- pictures ----------
_net = None
def matte(im):
    global _net
    if _net is None: _net = ort.InferenceSession(f"{HERE}/u2netp.onnx", providers=["CPUExecutionProvider"])
    x = cv2.resize(im[:, :, ::-1], (320, 320), interpolation=cv2.INTER_AREA).astype(np.float32); x = (x / max(1, x.max()) - [.485, .456, .406]) / [.229, .224, .225]
    m = _net.run(None, {_net.get_inputs()[0].name: x.transpose(2, 0, 1)[None].astype(np.float32)})[0][0, 0]
    return np.clip(((m - m.min()) / max(1e-6, m.max() - m.min()) - 0.35) / 0.35, 0, 1)


def faces(im):
    h, w = im.shape[:2]; k = 720 / w; r = cv2.FaceDetectorYN.create(f"{HERE}/face_yunet.onnx", "", (720, int(h * k)), 0.55).detect(cv2.resize(im, (720, int(h * k))))[1]
    return [] if r is None else [tuple(float(v) / k for v in f[:4]) for f in r if f[2] * f[3] > 1400]


class Shot:
    def __init__(s, i, data, d, voice, fx, last=False):
        s.last = last; s.i, s.d, s.voice, s.fx, s.words = i, d, voice, fx, data["words"]
        s.clip, path = False, f"{WORK}/v{i}.mp4"
        if data.get("clip"):
            try: fetch(data["clip"], path); s.length = probe(path); s.clip = True
            except subprocess.CalledProcessError: pass
        if s.clip: s.load(); s.clip = len(s.fr) > 24
        if not s.clip: fetch(data["image"], f"{WORK}/i{i}.png"); s.load()
        s.h, s.w = s.fr[0].shape[:2]; s.base = max(W / s.w, H / s.h); s.mt = {}
        s.at = {t: faces(s.frame(t)) for t in np.linspace(0.05, d - 0.1, 6)}
        s.camera()

    def load(s):
        s.fr = []
        if s.clip:
            c = cv2.VideoCapture(f"{WORK}/v{s.i}.mp4")
            while True:
                ok, im = c.read()
                if not ok or len(s.fr) >= 300: break
                s.fr.append(im)
        else: s.fr = [cv2.imread(f"{WORK}/i{s.i}.png")]

    def free(s): s.fr = []; s.mt.clear()                       # only the shots on screen stay in memory

    def index(s, t):
        n = len(s.fr); k = max(s.d + TR, (n - 1) / 24) if n > 1 else 1   # slowed to fit, never looped, never sped up
        return int(min(n - 1, max(0, t / k * (n - 1))))

    def frame(s, t): return s.fr[s.index(t)]

    def camera(s):
        mid = s.at[list(s.at)[2]]; ok = [f for f in mid if f[0] > 6 and f[0] + f[2] < s.w - 6]
        big = max((f[2] for f in ok), default=0); ok = [f for f in ok if f[2] > big * 0.6]
        ok.sort(key=lambda f: abs(f[0] + f[2] / 2 - s.w / 2) / s.w - 0.4 * f[2] / big)          # the main person is the big one near the middle
        if len(ok) > 2: ok = ok[:1]                                                              # a group: stay on the main person
        c = [(f[0] + f[2] / 2, f[1] + f[3] / 2) for f in ok]; win = W / s.base
        if not c: cx, cy, focus = s.w / 2, s.h / 2, (s.w / 2, s.h * 0.42)
        else:
            xs = [f[0] for f in ok] + [f[0] + f[2] for f in ok]
            span = max(xs) - min(xs); both = len(c) == 2 and span < win * 0.95                     # two people who fit stay in the picture together
            cx, cy = ((min(xs) + max(xs)) / 2 if both else c[0][0]), s.h / 2
            focus = (cx, (c[0][1] + c[1][1]) / 2) if both else c[-1]
        zoom = 1.26 if len(c) == 1 and big / s.w < 0.16 else 1.14
        if c and both: zoom = max(1.04, min(1.16, win * 0.97 / span))
        when = next((f["at"] for f in reversed(s.fx) if f["at"] > 0.9), next((f["at"] + 2.1 for f in s.fx if f["type"] == "strike"), None))
        if when is None: when = min((w[1] for w in s.words if w[1] > s.voice * 0.45), default=s.voice / 2)
        s.punch = when; s.A, s.B = (cx, cy, 1.0), (focus[0], focus[1] + s.h * 0.06, zoom)
        if s.i % 3 == 2 and len(c) < 2: s.A, s.B = s.B, s.A       # sometimes it opens up instead
        s.snap = 0.16 if s.i == 0 else 0                             # the hook starts close and snaps back

    def cam(s, t):
        k = ease((t - s.punch) / 0.34); x, y, z = (a + (b - a) * k for a, b in zip(s.A, s.B)); z *= (1 + 0.035 * t / s.d) * (1 + s.snap * (1 - ease(t / 0.5)))
        S = s.base * z; hw, hh = W / 2 / S, H / 2 / S
        return S, min(max(x, hw), s.w - hw), min(max(y, hh), s.h - hh)

    def matrix(s, t):
        S, x, y = s.cam(t); return np.float32([[S, 0, W / 2 - S * x], [0, S, H / 2 - S * y]])

    def mask(s, t):
        k = s.index(t) // 3 * 3
        if k not in s.mt: s.mt[k] = cv2.resize(matte(s.fr[min(k, len(s.fr) - 1)]), (s.w, s.h), interpolation=cv2.INTER_CUBIC)
        return np.clip(cv2.warpAffine(s.mt[k], s.matrix(t), (W, H)), 0, 1)

    def face_boxes(s, a, b):
        out = []
        for t in np.linspace(a, b, 5):
            S, x, y = s.cam(t); near = min(s.at, key=lambda q: abs(q - t))
            out += [(W / 2 + S * (f[0] - .12 * f[2] - x), H / 2 + S * (f[1] - .22 * f[3] - y), W / 2 + S * (f[0] + 1.12 * f[2] - x), H / 2 + S * (f[1] + 1.1 * f[3] - y)) for f in s.at[near]]
        return out

    def behind(s, f, w, h, B):
        """at the top, with the character in front of it, if every letter stays at least about 2/3 visible"""
        if f["type"] not in ("big", "number"): return False
        al = f["img"][:, :, 3] > 0.5; y = TOP + 20 + h / 2; worst = 0; x0 = int(W / 2 - w / 2); cols = np.where(al.any(0))[0]
        cells = np.array_split(np.arange(cols[0], cols[-1] + 1), max(3, len(f["text"])))
        for t in np.linspace(f["at"], f["end"] - 0.05, 4):
            m = s.mask(t)[int(y - h / 2):int(y - h / 2) + h, max(0, x0):x0 + w]
            for c in cells:
                z = al[:m.shape[0]][:, c]; worst = max(worst, float((m[:, c] * z).sum() / max(1, z.sum())))
        if worst > 0.34 or (worst <= 0.02 and any(b[1] < y + h / 2 and b[3] > y - h / 2 and b[2] > W / 2 - w / 2 and b[0] < W / 2 + w / 2 for b in B)): return False
        f["y"], f["behind"] = y, worst > 0.02; return True

    def place(s):
        """behind the character if every letter stays readable, else in front where there is no face, else not at all"""
        keep = []
        for n, f in enumerate(s.fx):
            f["end"] = s.fx[n + 1]["at"] - 0.05 if n + 1 < len(s.fx) else min(s.d, s.voice + 0.15) if s.last else s.d
            f["end"] = min(f["end"], f["at"] + {"strike": 2.0, "name": 2.6}.get(f["type"], 99))
            B = s.face_boxes(f["at"], f["end"]); f["y"], f["behind"], f["k"] = None, False, 1.0; f["row"] = lines_of(f["text"], SANS, 190, 930, 2)[1]
            for most in ((2, 1) if f["type"] == "big" and " " in f["text"] else (2,)):          # two rows, else one row, behind the character
                im = art(f["type"], f["text"], most); f["img"], (w, h) = ready(im), im.size
                if s.behind(f, w, h, B): break
            if f["y"] is None: im = art(f["type"], f["text"]); f["img"], (w, h) = ready(im), im.size
            if f["y"] is None:
                low, high = CAP_Y - 90 - h / 2, TOP + h / 2
                spots = [high, low] if f["type"] in ("quote", "number", "strike") else [low, high]
                for k in (1.0, 0.86, 0.74):
                    for y in spots:
                        yy = (TOP + h * k / 2) if y == high else (CAP_Y - 90 - h * k / 2)
                        b = [q for q in B if min(q[2], W / 2 + w * k / 2) - max(q[0], W / 2 - w * k / 2) > 18 and min(q[3], yy + h * k / 2) - max(q[1], yy - h * k / 2) > 18]
                        if not b and f["y"] is None: f["y"], f["k"] = yy, k
            if f["y"] is None: print(f"   {s.i+1}: no free place for '{f['text']}', left out"); continue
            keep.append(f); print(f"   {s.i+1}: {f['type']} '{f['text']}' at {f['at']:.2f}s", "behind" if f["behind"] else "front", round(f["y"]), f["k"])
        s.fx = keep

    def draw(s, t):
        if not s.fr: s.load()
        t = min(max(t, 0), s.d + TR); im = cv2.warpAffine(s.frame(t), s.matrix(t), (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
        for f in s.fx:
            q = t - f["at"]
            if q < 0 or t > f["end"]: continue
            img, y, a = f["img"], f["y"], min(1, q / 0.08) * (min(1, (f["end"] - t) / 0.12) if f["end"] < s.d else 1)
            if f["type"] == "number" and q < 0.55 and f["value"] >= 10:       # counts up to the spoken value
                v = int(f["value"] * ease(q / 0.55)); txt = re.sub(r"\d[\d.,]*", f"{v:,}", f["text"], count=1)
                key = f"n{txt}"; f.setdefault("c", {}); img = f["c"].setdefault(key, ready(art("number", txt.rjust(len(f["text"]))))) if len(txt) > 1 else img
            sc = f["k"] * (1.0 + 0.7 * (1 - ease(q / 0.16)) if f["type"] == "stamp" else pop(q / 0.26))
            if f["type"] in ("plate", "name", "quote"): y += 60 * (1 - ease(q / 0.3))
            paste(im, img, W / 2, y, sc, a, s.mask(t) if f["behind"] else None)
            if f["type"] == "strike" and q > 0.5:
                k = ease((q - 0.5) / 0.28); hh = img.shape[0] * f["k"]; wd = int(np.where((img[:, :, 3] > .5).any(0))[0].size * f["k"] * 0.54)
                rows = max(1, round(hh / f["k"] / (f["row"] * 0.98)))
                for r_ in range(rows):                                    # one line through each row of letters
                    e, c_ = min(1, max(0, k * rows - r_)), y - hh / 2 + f["k"] * f["row"] * (0.61 + 0.98 * r_)
                    p = lambda v: (int(W / 2 - wd + 2 * wd * v), int(c_ + 12 - 24 * v))
                    if e > 0: cv2.line(im, p(0), p(e), INK[::-1], 34, cv2.LINE_AA); cv2.line(im, p(0), p(e), RED[::-1], 20, cv2.LINE_AA)
        return im


# ---------- transitions: every shot becomes an object in the next one ----------
_yy, _xx = np.mgrid[0:H, 0:W].astype(np.float32)
def card(bg, im, scale, dx, dy, shade):
    """im as a rounded card over a darkened bg"""
    bg = (bg * shade).astype(np.uint8); w, h = int(W * scale), int(H * scale); r = int(70 * min(1, (1 - scale) * 5))
    c = np.dstack([cv2.resize(im, (w, h), interpolation=cv2.INTER_AREA).astype(np.float32) / 255, np.ones((h, w), np.float32)])
    if r > 1:
        m = np.zeros((h, w), np.uint8); cv2.rectangle(m, (r, 0), (w - r, h), 255, -1); cv2.rectangle(m, (0, r), (w, h - r), 255, -1)
        for x, y in ((r, r), (w - r - 1, r), (r, h - r - 1), (w - r - 1, h - r - 1)): cv2.circle(m, (x, y), r, 255, -1, cv2.LINE_AA)
        c *= (m.astype(np.float32) / 255)[:, :, None]
    paste(bg, c, W / 2 + dx, H / 2 + dy); return bg


def slide(a, b, k, axis, sign):
    n = H if axis == 0 else W; o = int(n * k); blur = int(90 * np.sin(np.pi * k)) | 1
    both = np.concatenate([a, b] if sign > 0 else [b, a], axis=axis); st = o if sign > 0 else n - o
    im = both[st:st + n] if axis == 0 else both[:, st:st + n]
    return cv2.blur(im, (1, blur) if axis == 0 else (blur, 1)) if blur > 2 else im


def transition(kind, a, b, x):
    k = smooth(x)
    if kind == "card": return card(cv2.resize(b, None, fx=1, fy=1), a, 1 - 0.42 * ease(x * 1.7), 0, -H * 1.0 * ease((x - 0.35) / 0.65) ** 2, 0.45 + 0.55 * k)
    if kind == "rise": return card(a, b, 0.58 + 0.42 * smooth((x - 0.4) / 0.6), 0, H * 0.95 * (1 - ease(x * 1.5)), 1 - 0.5 * k)
    if kind == "left": return slide(a, b, k, 1, 1)
    if kind == "right": return slide(a, b, k, 1, -1)
    if kind == "up": return slide(a, b, k, 0, 1)
    z = 1 + 1.6 * k * k if x < 0.5 else 1.35 - 0.35 * ease((x - 0.5) * 2); im = a if x < 0.5 else b                 # "zoom": through the picture
    M = np.float32([[z, 0, W / 2 * (1 - z)], [0, z, H * 0.42 * (1 - z)]]); im = cv2.warpAffine(im, M, (W, H)); b_ = int(26 * np.sin(np.pi * x)) | 1
    return cv2.blur(im, (b_, b_)) if b_ > 2 else im


ORDER = ["card", "left", "zoom", "rise", "right", "card", "zoom", "up", "left"]


# ---------- captions: 1-4 words, the spoken one lights up ----------
def caption(chunk, on):
    txt, size = [w[0] for w in chunk], 84
    while F(CAPS, size).getlength(" ".join(txt)) > 900 and size > 40: size -= 2
    f = F(CAPS, size); im = Image.new("RGBA", (W, 170), (0, 0, 0, 0)); d = ImageDraw.Draw(im); x = W / 2 - f.getlength(" ".join(txt)) / 2
    for k, w in enumerate(txt):
        d.text((x, 115), w, font=f, anchor="ls", fill=AMBER if k == on else (255, 255, 255), stroke_width=10, stroke_fill=INK); x += f.getlength(w + " ")
    return ready(im)


# ---------- sound ----------
def bed(path, dur, cuts, stop):
    """Dry, sneaky pizzicato (made in code, no licence needed). It stops for the beat before the punchline and comes back on it."""
    SR = 48000; n = int(dur * SR); mix = np.zeros(n + SR); rng = np.random.default_rng(7); beat = 60 / 112
    hz = lambda m: 440 * 2 ** ((m - 69) / 12)
    def pluck(t, m, g, ln=0.9):
        L = int(ln * SR); q = np.arange(L) / SR; f = hz(m); s = int(t * SR)
        w = sum(np.sin(2 * np.pi * f * h * q) * np.exp(-q * (3.5 + 3 * h)) / h ** 1.3 for h in range(1, 7)) + 0.25 * rng.uniform(-1, 1, L) * np.exp(-q * 160)
        e = min(len(mix), s + L); mix[s:e] += g * w[:e - s]
    def shaker(t, g): L = int(.05 * SR); s = int(t * SR); mix[s:s + L] += g * np.diff(rng.uniform(-1, 1, L + 1)) * np.exp(-np.arange(L) / SR * 90)
    chords = [(45, (57, 60, 64)), (45, (57, 60, 65)), (40, (56, 59, 64)), (45, (57, 60, 64)), (50, (57, 62, 65)), (45, (57, 60, 64)), (40, (56, 59, 62)), (45, (57, 60, 64))]
    tune = [(0, 76), (.5, 75), (1, 76), (2, 72), (3, 69), (3.5, 71)]
    a, b = stop; t0 = b - np.ceil(b / beat) * beat; k = 0; t = t0          # the grid lands on the punchline
    while t < dur - 0.4:
        bar, pos = divmod(k, 4); root, ch = chords[bar % 8]
        if t >= 0 and not a - 0.05 <= t < b - 0.05:
            if pos % 2 == 0: pluck(t, root if pos == 0 else root + 7 - 12 * (root > 45), 0.55)
            else: [pluck(t, m, 0.17, 0.3) for m in ch]
            shaker(t + beat / 2, 0.05)
            if bar % 2 == 1:
                for o, m in tune:
                    if int(o) == pos: pluck(t + (o - int(o)) * beat, m, 0.13, 0.4)
            if pos == 0:                                                 # soft held chord, so the gaps between lines are never dead
                L = min(int(4 * beat * SR), max(0, int((a - t) * SR)) if t < a < t + 4 * beat else 10 ** 9); q = np.arange(L) / SR; st = int(t * SR); L = min(L, len(mix) - st); q = q[:L]
                env = np.minimum(1, q / 0.12) * np.minimum(1, (q[-1] - q) / 0.15) if L > 10 else 0
                if L > 10: mix[st:st + L] += 0.055 * env * sum(np.sin(2 * np.pi * hz(m) * q) + 0.35 * np.sin(4 * np.pi * hz(m) * q) for m in (root + 12,) + ch)
        t += beat; k += 1
    end = max(0, dur - 0.55); [pluck(end, m, 0.4, 0.55) for m in (45, 57, 60, 64)]
    mix = mix[:n]; mix /= np.abs(mix).max() * 1.2; f = int(.05 * SR); mix[-f:] *= np.linspace(1, 0, f)
    import wave
    with wave.open(path, "w") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((mix * 32767).astype(np.int16).tobytes())


def main():
    data = json.load(open(sys.argv[1])); out = sys.argv[2]; shots = data["shots"]
    if len(shots) < 4: raise SystemExit("too few shots")
    os.makedirs(WORK, exist_ok=True); n = len(shots); kick = n - 2
    plan = data.get("plan") or []
    if isinstance(plan, str): plan = json.loads(plan)
    fx = check_plan(shots, plan, str(data.get("title") or "").strip())
    S, starts, t = [], [], 0.0
    for i, s in enumerate(shots):
        voice = s["words"][-1][2]; d = round((voice + (TAIL if i == n - 1 else BEAT if i == kick - 1 else GAP)) * FPS) / FPS
        fetch(s["audio"], f"{WORK}/a{i}.mp3"); q = Shot(i, s, d, voice, fx[i], i == n - 1); q.place(); q.free(); S.append(q); starts.append(t); t += d
        print(i + 1, "clip" if q.clip else "STILL", d, "punch", round(q.punch, 2), flush=True)
    total, cuts = t, starts[1:]
    caps = []
    for q, st in zip(S, starts):
        g = chunks(q.words)
        for c_i, c in enumerate(g):
            end = g[c_i + 1][0][1] if c_i + 1 < len(g) else min(q.voice + 0.15, q.d)
            for k, w in enumerate(c): caps.append((st + w[1] if k else st + c[0][1], st + (c[k + 1][1] if k + 1 < len(c) else end), c, k, st + c[0][1]))
    cta = [ready(art("name", "¿A quién conoces así?")), None]
    sig = Image.new("RGBA", (W, 110), (0, 0, 0, 0)); ImageDraw.Draw(sig).text((W / 2, 55), "Emprendedor Digital", font=F(CAPS, 58), anchor="mm", fill=(255, 255, 255), stroke_width=8, stroke_fill=INK); cta[1] = ready(sig)
    ct = starts[-1] + S[-1].voice + 0.2
    B = S[-1].face_boxes(S[-1].voice, S[-1].d); hc = cta[0].shape[0]
    cy = TOP + hc / 2 if not any(b[1] < TOP + hc for b in B) else CAP_Y - 150 - hc / 2
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-crf", "20", "-preset", "medium", "-pix_fmt", "yuv420p", f"{WORK}/pic.mp4"], stdin=subprocess.PIPE)
    N, cache = round(total * FPS), {}
    for fr in range(N):
        t = fr / FPS; i = max(k for k in range(n) if starts[k] <= t + 1e-6); near = next((k for k, c in enumerate(cuts) if abs(t - c) < TR / 2), None)
        if near is not None:
            a, b, c = S[near], S[near + 1], cuts[near]
            im = transition(ORDER[near % len(ORDER)], a.draw(t - starts[near]), b.draw(max(0, t - c)), (t - c + TR / 2) / TR)
        else: im = S[i].draw(t - starts[i])
        im = np.ascontiguousarray(im)
        for a, b, c, k, first in caps:
            if a <= t < b:
                key = (first, k); cache.setdefault(key, caption(c, k)); paste(im, cache[key], W / 2, CAP_Y + 60, 0.9 + 0.1 * ease((t - first) / 0.1)); break
        if t >= ct:
            q = t - ct; paste(im, cta[0], W / 2, cy + 50 * (1 - ease(q / .3)), pop(q / 0.28), min(1, q / .08)); paste(im, cta[1], W / 2, CAP_Y + 60, 1, min(1, q / .3))
        ff.stdin.write(im.tobytes())
        for q in S[:i]:
            if q.fr and t > starts[q.i] + q.d + TR: q.free()
    ff.stdin.close()
    if ff.wait(): raise SystemExit("encoding failed")
    # sound: voice, bed under it (ducked), effects by add_sfx.py
    inp, g = [], []
    for i in range(n): inp += ["-i", f"{WORK}/a{i}.mp3"]; g.append(f"[{i}:a]aresample=48000,aformat=channel_layouts=mono,adelay={round(starts[i]*1000)}[a{i}]")
    g.append("".join(f"[a{i}]" for i in range(n)) + f"amix=inputs={n}:normalize=0,apad,atrim=0:{total:.4f}[v]")
    bed(f"{WORK}/bed.wav", total, cuts, (cuts[kick - 1] - BEAT - 0.1, cuts[kick - 1])); inp += ["-i", f"{WORK}/bed.wav"]
    g += ["[v]loudnorm=I=-15:TP=-2,aresample=48000,asplit[v1][v2]", f"[{n}:a]volume=0.62[m]", "[m][v2]sidechaincompress=threshold=0.03:ratio=4:attack=12:release=180[md]", "[v1][md]amix=inputs=2:normalize=0:duration=first,aformat=channel_layouts=stereo[o]"]
    run(["ffmpeg", "-v", "error", "-y", *inp, "-filter_complex", ";".join(g), "-map", "[o]", "-c:a", "pcm_s16le", f"{WORK}/mix.wav"])
    run(["ffmpeg", "-v", "error", "-y", "-i", f"{WORK}/pic.mp4", "-i", f"{WORK}/mix.wav", "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "pcm_s16le", f"{WORK}/raw.mov"])
    beats = [starts[q.i] + f["at"] + (0.5 if f["type"] == "strike" else 0) for q in S for f in q.fx] + [ct]
    open(f"{WORK}/beats.txt", "w").write("\n".join(f"{b:.3f}" for b in beats))
    src = f"{WORK}/raw.mov"
    try:
        run([sys.executable, f"{HERE}/add_sfx.py", src, f"{WORK}/sfx.mov", ",".join(str(round(c * FPS)) for c in cuts), "castlist", f"{WORK}/beats.txt"])
        run(["ffmpeg", "-v", "error", "-y", "-i", src, "-i", f"{WORK}/sfx.mov", "-filter_complex", "[0:a]volume=0.5[x];[1:a]volume=0.5[y];[x][y]amix=inputs=2:normalize=0:duration=first[o]",
             "-map", "0:v", "-map", "[o]", "-c:v", "copy", "-c:a", "pcm_s16le", f"{WORK}/soft.mov"]); src = f"{WORK}/soft.mov"     # voice as it was, effects at half
    except Exception as e: print("no sound effects:", e)
    r = subprocess.run(["ffmpeg", "-i", src, "-vn", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"], capture_output=True, text=True).stderr
    m = json.loads(r[r.rindex("{"):r.rindex("}") + 1])
    run(["ffmpeg", "-v", "error", "-y", "-i", src, "-af", f"loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true",
         "-ar", "48000", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out])
    run([sys.executable, f"{HERE}/check_flow.py", out, f"{total:.2f}"])   # size, length, sound, black or frozen: exit 1 = plain version


if __name__ == "__main__":
    main()
