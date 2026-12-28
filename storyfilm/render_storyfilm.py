#!/usr/bin/env python3
"""TriLaunchpad Reader Story Film renderer (ffmpeg).

Input: storyfilm/work/manifest.json (written by prepare_storyfilm.py) + downloaded assets in storyfilm/work/.
Output: storyfilm/work/out.mp4 (1080x1920, 30 fps, -14 LUFS).

Manifest keys used:
  lang, athlete, end_line, read_more, music,
  tts_text, offsets [[a,b], ...] (char ranges of each spoken segment in tts_text; last one = end_line),
  alignment {characters, character_start_times_seconds, character_end_times_seconds},
  segments [{say, visuals: ["broll"|"photo", ...]}]  (story segments, NOT including end_line),
  climax (index of the segment that gets the hero photo), clips (n downloaded), photos (n downloaded)

Optional (film style 2, only used when the manifest has them):
  plan: one list per story segment of shots, each {kind, at} where at = the spoken word the shot starts on:
        {kind:"photo", i} | {kind:"clip", i, crop:[x0,y0,x1,y1], from: seconds} |
        {kind:"number", i, text, over, word} (big text behind the person in real photo i, lands on word) |
        {kind:"split", top, bottom, top_label, bottom_label, bottom_at}
  end_photo: photo for the blurred end card;  karaoke: true = caption words light up as they are spoken
"""
import json, os, re, subprocess, sys

WD = sys.argv[1] if len(sys.argv) > 1 else "storyfilm/work"
HERE = os.path.dirname(os.path.abspath(__file__))
W, H, FPS, X = 1080, 1920, 30, 0.4
LEAD, GAP, END_CARD = 0.8, 0.9, 7.5
GRADE = ("eq=contrast=1.08:saturation=1.06:gamma=0.97,"
         "colorbalance=rs=-0.03:bs=0.04:rh=0.05:bh=-0.04,"
         "vignette=PI/5,noise=alls=4:allf=t")
FONT_B = os.path.join(HERE, "fonts", "InterDisplay-Bold.otf")
FONT_M = os.path.join(HERE, "fonts", "InterDisplay-Medium.otf")


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        sys.stderr.write(r.stderr[-3000:])
        raise SystemExit(f"ffmpeg failed: {' '.join(cmd[:6])}...")


def esc(t):
    return (str(t).replace("\\", "\\\\").replace(":", "\\:").replace("'", "’")
            .replace("%", "\\%").replace(",", "\\,"))


def wrap(text, width=30):
    words, lines, cur = text.split(), [], ""
    for w in words:
        if cur and len(cur) + 1 + len(w) > width:
            lines.append(cur); cur = w
        else:
            cur = (cur + " " + w).strip()
    if cur:
        lines.append(cur)
    return lines


def music_beats(path):
    """Beat times (s) of one pass of the music track, and the track length."""
    import librosa
    y, sr = librosa.load(path, sr=22050, mono=True)
    _, fr = librosa.beat.beat_track(y=y, sr=sr)
    return [float(b) for b in librosa.frames_to_time(fr, sr=sr)], len(y) / sr


def vo_envelope(path, sr=16000, hop=0.01):
    """10 ms RMS envelope of the voice track ([] if it cannot be read)."""
    try:
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", str(sr), "-f", "s16le", "-"],
                             capture_output=True, check=True).stdout
    except Exception:
        return []
    import array
    a = array.array("h", raw)
    n = int(sr * hop)
    return [(sum(x * x for x in a[i:i + n]) / n) ** 0.5 for i in range(0, len(a) - n, n)]


def quietest(env, t0, t1, hop=0.01):
    """Time (s) of the quietest 10 ms frame between t0 and t1."""
    i0, i1 = max(0, int(t0 / hop)), min(len(env) - 1, int(t1 / hop))
    if i1 <= i0:
        return (t0 + t1) / 2
    k = min(range(i0, i1 + 1), key=lambda i: env[i])
    return k * hop + hop / 2


# ---------- film style 2: real photos cut out, split screen, spoken-word captions ----------
_matte = {}


def have(kind, ext):
    """indexes of the photos or clips that really downloaded"""
    return sorted(int(x.group(1)) for n in os.listdir(WD) for x in [re.fullmatch(kind + r"(\d+)\." + ext, n)] if x)


def shows_face(k):
    """True when generated clip k shows a clear face: an invented person must never pass for the athlete"""
    import cv2
    c, hits, n = cv2.VideoCapture(os.path.join(WD, f"clip{k}.mp4")), 0, 0
    d = cv2.FaceDetectorYN.create(os.path.join(HERE, "..", "scripts", "face_yunet.onnx"), "", (540, 960), 0.75)
    while True:
        ok, f = c.read()
        if not ok:
            break
        if n % 12 == 0:
            r = d.detect(cv2.resize(f, (540, 960)))[1]
            hits += r is not None and any(x[2] > 34 for x in r)
        n += 1
    return hits >= 2


def safe_plan(plan, segs):
    """Every shot points at a file that exists; faces in generated clips are swapped for something real."""
    P, C = have("photo", "jpg"), have("clip", "mp4")
    bad = [k for k in C if shows_face(k)]
    if bad:
        print(f"clips with a face left out: {bad}")
    C = [k for k in C if k not in bad]
    used_p = {x["i"] for l in plan for x in l if x["kind"] in ("photo", "number")}
    used_c = {x["i"] for l in plan for x in l if x["kind"] == "clip"}
    spare_c = [k for k in C if k not in used_c]
    out = []
    for i, l in enumerate(plan):
        row = []
        for x in l:
            x = dict(x)
            if x["kind"] in ("photo", "number") and x["i"] not in P or x["kind"] == "split" and not {x["top"], x["bottom"]} <= set(P):
                x = dict(kind="clip", i=-1, **({"at": x["at"]} if x.get("at") else {}))
            if x["kind"] == "clip" and x["i"] not in C:
                rest = [p for p in P if p not in used_p]
                if spare_c:
                    x["i"] = spare_c.pop(0)
                elif row or len(l) > 1:  # the other shot of this sentence simply holds longer
                    continue
                elif C:
                    x["i"] = C[i % len(C)]
                elif rest:
                    x.update(kind="photo", i=rest[0]); used_p.add(rest[0])
                else:
                    x.update(kind="photo", i=P[i % len(P)])
            row.append(x)
        out.append(row or [dict(kind="clip", i=C[i % len(C)]) if C else dict(kind="photo", i=P[i % len(P)])])
    return out


def matte(idx):
    """subject mask (uint8) of photo idx at its own size"""
    if idx not in _matte:
        import numpy as np
        from PIL import Image, ImageOps
        from rembg import new_session, remove
        if "s" not in _matte:
            _matte["s"] = new_session("isnet-general-use")
        im = ImageOps.exif_transpose(Image.open(os.path.join(WD, f"photo{idx}.jpg"))).convert("RGB")
        m = np.array(remove(im, session=_matte["s"], only_mask=True))
        _matte[idx] = (np.array(im), np.clip((m.astype(int) - 40) * 1.3, 0, 255).astype("uint8"))
    return _matte[idx]


def frame_photo(idx, w, h, want_mask=False, dx=0.0):
    """photo idx cropped to w x h around the people in it, never around the middle of the file"""
    import cv2, numpy as np
    im, m = matte(idx)
    H0, W0 = im.shape[:2]
    cw, chh = (W0, W0 * h / w) if W0 / H0 < w / h else (H0 * w / h, H0)
    ys, xs = np.nonzero(m > 128)
    cx, cy = (np.median(xs), np.median(ys)) if len(xs) > 0.01 * m.size else (W0 / 2, H0 / 2)
    det = cv2.FaceDetectorYN.create(os.path.join(HERE, "..", "scripts", "face_yunet.onnx"), "", (W0, H0), 0.6)
    F = det.detect(im[:, :, ::-1].copy())[1]
    if F is not None:
        F = [f for f in F if f[2] * f[3] > 0.25 * max(g[2] * g[3] for g in F)]
        if cw < W0 * 0.98:
            cx = 0.5 * cx + 0.5 * float(np.mean([f[0] + f[2] / 2 for f in F]))
        if chh < H0 * 0.98:
            cy = float(min(f[1] for f in F)) + chh * (0.32 if h > w else 0.22)
    cx += dx * cw
    x0, y0 = int(max(0, min(W0 - cw, cx - cw / 2))), int(max(0, min(H0 - chh, cy - chh / 2)))
    cut = lambda a: cv2.resize(a[y0:y0 + int(chh), x0:x0 + int(cw)], (w, h), interpolation=cv2.INTER_LANCZOS4)
    return (cut(im), cut(m)) if want_mask else cut(im)


def pipe(out_cmd, nf, fn):
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                          "-r", str(FPS), "-i", "-", "-vf", GRADE, *out_cmd], stdin=subprocess.PIPE)
    for k in range(nf):
        p.stdin.write(fn(k).tobytes())
    p.stdin.close()
    if p.wait():
        raise SystemExit("ffmpeg pipe failed")


def soft(x):
    x = min(1.0, max(0.0, x))
    return 1 - (1 - x) ** 4


def text_layer(items):
    """RGBA layer; items = (text, font, size, cx, baseline_y, color)"""
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for t, f, z, cx, y, c in items:
        d.text((cx, y), t, font=ImageFont.truetype(f, z), fill=c, anchor="ms")
    return np.array(im)


def over(bg, layer, a=1.0):
    import cv2
    al = cv2.convertScaleAbs(layer[:, :, 3], alpha=a)
    al = cv2.merge([al, al, al])
    return cv2.add(cv2.multiply(bg, 255 - al, scale=1 / 255), cv2.multiply(layer[:, :, :3], al, scale=1 / 255))


def zoom(a, z, cy=0.6):
    import cv2, numpy as np
    return cv2.warpAffine(a, np.float32([[z, 0, W / 2 * (1 - z)], [0, z, H * cy * (1 - z)]]), (W, H), borderMode=cv2.BORDER_REPLICATE)


def place_number(sp):
    """Where does the big number read best behind the athlete? Tries crops, sizes and a gap for the body in the
    middle; every letter must stay at least 70 % visible. None = it cannot be read in this photo."""
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont
    best, base = None, (frame_photo(sp["i"], W, H, True)[1] > 110).sum()
    for dx in (0, -0.06, 0.06, -0.12, 0.12, -0.18, 0.18, -0.24, 0.24):
        im, m = frame_photo(sp["i"], W, H, True, dx)
        if (m > 110).sum() < 0.97 * base or (m[:, :12] > 110).mean() + (m[:, -12:] > 110).mean() > 0.12:
            continue  # this crop would cut into the people
        for size in (620, 520, 440, 360, 300):
            f = ImageFont.truetype(FONT_B, size)
            for gap in (0, 120, 240, 360):  # opens the space between the words of "2 h"
                ws = [f.getlength(c) + (gap if c == " " else 0) for c in sp["text"]]
                if sum(ws) > 1000 or (gap and " " not in sp["text"]):
                    continue
                for y in (300, 420):
                    for cx in ([W / 2] if sum(ws) > 700 else [W / 2, sum(ws) / 2 + 40, W - sum(ws) / 2 - 40]):
                        x, pos, hid = cx - sum(ws) / 2, [], []
                        for c, w in zip(sp["text"], ws):
                            if c != " ":
                                g = Image.new("L", (W, H))
                                ImageDraw.Draw(g).text((x, y + size * 0.74), c, 255, font=f, anchor="ls")
                                g = np.array(g) > 128
                                hid.append(float((m[g] > 110).mean()))
                                pos.append((c, x))
                            x += w
                        if max(hid) > 0.28:
                            continue
                        score = size + (90 if sum(hid) > 0.06 else 0) - 260 * abs(dx) - 0.25 * gap - 400 * max(hid)
                        if best is None or score > best[0]:
                            best = (score, dx, size, y, pos, cx, hid)
    return best


def number_shot(sp, nf, land, out_cmd):
    """big number standing behind the athlete in their own photo; land = second it lands on its word"""
    import cv2, numpy as np
    from PIL import Image, ImageDraw, ImageFont
    pl = place_number(sp)
    im, m = frame_photo(sp["i"], W, H, True, pl[1] if pl else 0)
    if not pl:  # no readable place: the photo alone is stronger than half a number
        print("number left out: not readable behind the athlete")
        return pipe(out_cmd, nf, lambda k: zoom(im, 1 + 0.05 * k / nf))
    _, _, size, y, pos, cx, hid = pl
    print(json.dumps({"number": sp["text"], "size": size, "crop_shift": pl[1], "hidden_per_letter": [round(h, 2) for h in hid]}))
    dark = cv2.convertScaleAbs(im, alpha=0.62)
    cut = np.dstack([im, m])
    lay0 = Image.new("RGBA", (W, H), (255, 255, 255, 0))
    d, f = ImageDraw.Draw(lay0), ImageFont.truetype(FONT_B, size)
    for c, x in pos:
        d.text((x, y + size * 0.74), c, font=f, fill=(255, 255, 255, 255), anchor="ls")
    if sp.get("over"):
        d.text((pos[0][1] + 14, y - 14), sp["over"], font=ImageFont.truetype(FONT_B, 92), fill=(255, 255, 255, 255), anchor="ls")
    num = np.array(lay0)

    def fn(k):
        t, z = k / FPS, 1 + 0.05 * k / nf
        p = soft((t - land + 0.25) / 0.6)
        bg = zoom(cv2.addWeighted(im, 1 - p, dark, p, 0), z)
        if p > 0:
            lay = np.roll(num, int((1 - p) * 160), axis=0) if p < 1 else num
            bg = over(bg, zoom(lay, 1 + 0.02 * k / nf), p)
        return over(bg, zoom(cut, z * (1 + 0.012 * p))) if p > 0 else bg
    pipe(out_cmd, nf, fn)


def split_shot(sp, nf, second, out_cmd):
    """then and now: the first photo fills the top, the second rises on its word"""
    import numpy as np
    h = H // 2 - 4
    a, b = frame_photo(sp["top"], W, h), frame_photo(sp["bottom"], W, h)
    full = frame_photo(sp["top"], W, H)
    la = text_layer([(sp.get("top_label", ""), FONT_B, 84, 190, h - 56, (255, 255, 255, 255))])
    lb = text_layer([(sp.get("bottom_label", ""), FONT_B, 84, 150, h + 8 + 108, (255, 255, 255, 255))])
    shade = np.linspace(0, 1, h)[:, None, None] ** 3 * 0.55
    a, b2 = (a * (1 - shade)).astype("uint8"), b
    import cv2

    def fn(k):
        t = k / FPS
        p = soft((t - second + 0.2) / 0.7)
        f = np.full((H, W, 3), 245, "uint8")
        z = 1 + 0.04 * k / nf
        if p < 1:
            f[:] = cv2.convertScaleAbs(zoom(full, 1 + 0.03 * k / nf), alpha=0.92)
        if p > 0:
            zz = lambda x: cv2.warpAffine(x, np.float32([[z, 0, W / 2 * (1 - z)], [0, z, h * .4 * (1 - z)]]), (W, h), borderMode=cv2.BORDER_REPLICATE)
            ya, yb = int(-(1 - p) * h), int(H - p * h)
            if p < 1:  # the full picture tightens into the top half
                f[:h] = cv2.addWeighted(f[:h], 1 - p, zz(a), p, 0)
            else:
                f[:h] = zz(a)
            f[max(h, yb - 8):yb] = 245
            f[yb:] = zz(b2)[: H - yb]
            f = over(over(f, la, p), lb, p)
        return f
    pipe(out_cmd, nf, fn)


def karaoke_ass(path, caps):
    """caps: (start, end, [(word, t0), ...]); words not spoken yet are dim, spoken ones are bright"""
    ts = lambda t: f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"
    L = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "WrapStyle: 2", "", "[V4+ Styles]",
         "Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
         "Style: C,Inter Display,62,&H00FFFFFF,&H50000000,&H90000000,-1,1,3,2,5,80,80,0,1", "", "[Events]",
         "Format: Layer, Start, End, Style, MarginL, MarginR, MarginV, Effect, Text"]
    for a, b, ws, low in caps:
        lines, n = wrap(" ".join(w for w, _ in ws), 30), 0
        for k in range(-1, len(ws)):
            t0 = a if k < 0 else max(a, ws[k][1] - 0.04)
            t1 = b if k + 1 >= len(ws) else max(a, ws[k + 1][1] - 0.04)
            if t1 - t0 < 0.01:
                continue
            n, out = 0, []
            for ln in lines:
                cells = []
                for w in ln.split():
                    cells.append(("{\\alpha&H00&}" if n <= k else "{\\alpha&H80&}") + w)
                    n += 1
                out.append(" ".join(cells))
            L.append(f"Dialogue: 0,{ts(t0)},{ts(t1)},C,0,0,0,,{{\\pos(540,{1610 if low else 1480})}}" + "\\N".join(out))
    open(path, "w", encoding="utf-8").write("\n".join(L) + "\n")


def main(style2=True):
    m = json.load(open(os.path.join(WD, "manifest.json")))
    if not style2:
        m = {k: v for k, v in m.items() if k not in ("plan", "end_photo", "karaoke")}
    al = m["alignment"]
    ch, st, en = al["characters"], al["character_start_times_seconds"], al["character_end_times_seconds"]
    n = len(st)

    def t_first(a, b):
        for i in range(a, min(b, n)):
            if not ch[i].isspace():
                return st[i]
        return st[min(a, n - 1)]

    def t_last(a, b):
        for i in range(min(b, n) - 1, a - 1, -1):
            if not ch[i].isspace():
                return en[i]
        return en[min(b, n) - 1]

    offs = m["offsets"]
    segs = m["segments"]
    if len(offs) != len(segs) + 1:
        raise SystemExit(f"offsets ({len(offs)}) must be segments ({len(segs)}) + 1 (end line)")
    vo_src = [[max(0.0, t_first(a, b) - 0.05), t_last(a, b) + 0.12] for a, b in offs]
    # Neighbouring sentences in the TTS are often < 0.17 s apart, so the padded cuts overlapped: the tail of
    # piece k carried the first sound of piece k+1, which then played again when k+1 started ("repeated
    # first letter"). Cut each join at the quietest 10 ms of the real voice track between the two sentences.
    env = vo_envelope(os.path.join(WD, "vo.mp3"))
    for k in range(len(vo_src) - 1):
        e_k = t_last(*offs[k]); s_n = t_first(*offs[k + 1])
        cut = quietest(env, e_k - 0.03, s_n + 0.02) if env else (e_k + s_n) / 2
        vo_src[k][1] = min(vo_src[k][1], cut)
        vo_src[k + 1][0] = max(vo_src[k + 1][0], cut)
    vo_src = [tuple(v) for v in vo_src]

    # film timeline for each spoken piece
    film = []
    t = LEAD
    for i, (s, e) in enumerate(vo_src[:-1]):
        film.append(t)
        t += (e - s) + GAP
    story_end = t - GAP + 1.2
    card_start = story_end
    film.append(card_start + 1.2)  # end line spoken on the end card
    total = card_start + END_CARD

    def word_time(i, word):
        """film time of a spoken word in segment i (None if the line does not have it)"""
        a, b = offs[i]
        norm = lambda x: re.sub(r"[^\w]", "", x.lower())
        w = next((w for w in re.finditer(r"\S+", m["tts_text"][a:b]) if norm(w.group()) == norm(str(word or ""))), None)
        return film[i] + t_first(a + w.start(), a + w.end()) - vo_src[i][0] if w else None

    # visuals
    plan = m.get("plan") or []
    plan = safe_plan(plan, segs) if len(plan) == len(segs) else []
    P, C = have("photo", "jpg"), have("clip", "mp4")  # a failed download leaves a gap in the numbers
    nclips, nphotos = len(have("clip", "mp4")), len(have("photo", "jpg"))
    climax = int(m.get("climax", -1))
    hero = 0 if nphotos else None
    photo_pool = list(range(1, nphotos)) if nphotos > 1 else []
    clip_i, photo_i = 0, 0
    shots = []  # (kind, idx, start, end)
    for i, sg in enumerate(segs):
        v_start = 0.0 if i == 0 else film[i] - GAP * 0.5
        v_end = (film[i + 1] - GAP * 0.5) if i + 1 < len(segs) else card_start
        if i < len(plan) and plan[i]:
            sp, cuts = plan[i], [v_start]
            for k in range(1, len(sp)):
                t0 = word_time(i, sp[k].get("at"))
                cuts.append(max(cuts[-1] + 1.0, (t0 - 0.35) if t0 else v_start + k * (v_end - v_start) / len(sp)))
            cuts.append(v_end)
            for k, x in enumerate(sp):
                x["_seg"] = i
                shots.append((x["kind"], x, cuts[k], cuts[k + 1], "slow" if i == climax and k == 0 else "in"))
            continue
        vis = [v for v in (sg.get("visuals") or ["broll"]) if v in ("broll", "photo")] or ["broll"]
        if i == climax and hero is not None:
            vis = ["hero"]
        span = v_end - v_start
        while len(vis) > 1 and span / len(vis) < 1.7:
            vis.pop()
        step = span / len(vis)
        for k, v in enumerate(vis):
            a, b = v_start + k * step, v_start + (k + 1) * step
            if v == "hero":
                shots.append(("photo", P[hero], a, b, "slow"))
            elif v == "photo" and photo_pool:
                shots.append(("photo", P[photo_pool[photo_i % len(photo_pool)]], a, b, "in"))
                photo_i += 1
            elif nclips:
                shots.append(("clip", C[clip_i % nclips], a, b, None))
                clip_i += 1
            elif nphotos:
                shots.append(("photo", P[photo_i % nphotos], a, b, "in"))
                photo_i += 1
            else:
                raise SystemExit("No clips and no photos")
    music_offset = 0.0
    if os.environ.get("BEAT_SYNC") == "1" or m.get("beat_sync"):
        # librosa beat-sync: move every picture change (and the end card) to the nearest beat of the
        # music track, so the crossfade lands on the beat. Voice timing is never moved.
        base, L = music_beats(os.path.join(HERE, "music", f"{m.get('music', 'rise')}.mp3"))
        # If the track has a quiet intro (first beat later than 4 s), start the music so its first
        # beat (the drop) lands on the climax picture change. Otherwise start it from the top.
        hero_k = next((k for k, sh in enumerate(shots) if sh[4] == "slow"), None)
        if base and base[0] > 4 and hero_k:
            # >0: start the track later (short silence first); <0: start it part-way in
            music_offset = (base[0] - (shots[hero_k][2] + X / 2))
        beats = [b - music_offset + k * L for k in range(-1, int((total + 10) / L) + 2) for b in base]
        beats = [b for b in beats if b >= 0] or [0.0]
        MAXSHIFT, MINSHOT = (0.2, 1.0) if plan else (0.4, 1.2)
        moved = []
        for k in range(len(shots)):
            b = shots[k][3]
            want = min(beats, key=lambda x: abs((x - X / 2) - b)) - X / 2
            # only move to a beat that is close; music with no beat nearby (ambient intro) stays as is
            nb = want if abs(want - b) <= MAXSHIFT else b
            lo = shots[k][2] + MINSHOT
            hi = (shots[k + 1][3] - MINSHOT) if k + 1 < len(shots) else nb
            nb = max(lo, min(hi, nb))
            off = lambda t: round(abs(min(beats, key=lambda x: abs(x - (t + X / 2))) - (t + X / 2)) * 1000)
            moved.append((off(b), off(nb)))
            shots[k] = (shots[k][0], shots[k][1], shots[k][2], nb, shots[k][4])
            if k + 1 < len(shots):
                nk = shots[k + 1]
                shots[k + 1] = (nk[0], nk[1], nb, nk[3], nk[4])
        delta = shots[-1][3] - card_start
        card_start += delta
        film[-1] += delta
        total += delta
        print(json.dumps({"beat_sync": True, "music_offset_s": round(music_offset, 2), "cut_to_beat_ms_before_after": moved}))
    last_photo = P[hero] if hero is not None else None
    if str(m.get("end_photo", "")).isdigit() and int(m["end_photo"]) in P:
        last_photo = int(m["end_photo"])
    shots.append(("end", last_photo, card_start, total, None))

    os.makedirs(os.path.join(WD, "build"), exist_ok=True)
    # logo card (white plate so the navy/coral logo reads on dark)
    logo_card = os.path.join(WD, "build", "logo_card.png")
    run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=white:s=1120x380", "-i",
         os.path.join(HERE, "logo.png"), "-filter_complex",
         "[1:v]scale=1000:-1[l];[0:v][l]overlay=(W-w)/2:(H-h)/2,format=rgb24", "-frames:v", "1", logo_card])

    parts = []
    for i, (kind, idx, a, b, motion) in enumerate(shots):
        d = (b - a) + (X if i < len(shots) - 1 else 0)
        nf = max(1, int(round(d * FPS)))
        out = os.path.join(WD, "build", f"s{i:02d}.mp4")
        enc = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", out]
        spec = idx if isinstance(idx, dict) else {}
        idx = spec.get("i", idx) if spec else idx
        if kind == "number":
            number_shot(spec, nf, (word_time(spec["_seg"], spec.get("word")) or a + 0.8) - a, enc)
        elif kind == "split":
            split_shot(spec, nf, (word_time(spec["_seg"], spec.get("bottom_at")) or (a + b) / 2) - a, enc)
        elif kind == "photo" and spec:
            im = frame_photo(idx, W, H)
            pipe(enc, nf, lambda k: zoom(im, 1 + 0.08 * k / nf, 0.4))
        elif kind == "clip":
            src = os.path.join(WD, f"clip{idx}.mp4")
            c = spec.get("crop")
            vf = f"crop=iw*{c[2]-c[0]}:ih*{c[3]-c[1]}:iw*{c[0]}:ih*{c[1]}," if c else ""
            if spec.get("from"):
                vf = f"trim=start={spec['from']},setpts=PTS-STARTPTS," + vf
            vf += (f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS},"
                  f"tpad=stop_mode=clone:stop_duration=6,trim=duration={d:.3f},setpts=PTS-STARTPTS,{GRADE}")
            run(["ffmpeg", "-v", "error", "-y", "-i", src, "-an", "-vf", vf, *enc])
        elif kind == "photo":
            src = os.path.join(WD, f"photo{idx}.jpg")
            zmax = {"in": 1.10, "slow": 1.06}.get(motion, 1.08)
            vf = (f"scale={W*2}:{H*2}:force_original_aspect_ratio=increase,"
                  f"crop={W*2}:{H*2}:(iw-ow)/2:(ih-oh)*0.35,"
                  f"zoompan=z='1+({zmax}-1)*on/{nf}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={nf}:s={W}x{H}:fps={FPS},"
                  f"{GRADE}")
            run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-i", src, "-vf", vf, "-frames:v", str(nf), *enc])
        else:
            lines = [(m.get("end_line", ""), FONT_B, 92, 800, 1.2),
                     (m.get("athlete", ""), FONT_M, 54, 940, 2.6),
                     (m.get("read_more", ""), FONT_M, 40, 1220, 3.8),
                     ("triathlon.mx", FONT_B, 64, 1280, 3.8)]
            dts = []
            for s, f, fs, yy, stt in lines:
                if not s:
                    continue
                for k, ln in enumerate(wrap(s, 22 if fs > 80 else 40)):
                    dts.append(f"drawtext=fontfile={f}:text='{esc(ln)}':fontsize={fs}:fontcolor=white:"
                               f"x=(w-text_w)/2:y={yy - (len(wrap(s, 22 if fs > 80 else 40)) - 1) * fs + k * int(fs * 1.15)}:"
                               f"alpha='if(lt(t,{stt}),0,min(1,(t-{stt})/0.6))'")
            if idx is not None:
                src_in = ["-loop", "1", "-i", os.path.join(WD, f"photo{idx}.jpg")]
                bg = (f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},gblur=sigma=28,"
                      f"eq=brightness=-0.28:saturation=0.7,{GRADE}")
            else:
                src_in = ["-f", "lavfi", "-i", f"color=0x1A1A2E:s={W}x{H}:r={FPS}"]
                bg = f"[0:v]{GRADE}"
            fc = (f"{bg},{','.join(dts)}[bg];[1:v]scale=440:-1[lg];[bg][lg]overlay=(W-w)/2:1540:"
                  f"enable='gte(t,4.6)'[v]")
            run(["ffmpeg", "-v", "error", "-y", *src_in, "-loop", "1", "-i", logo_card, "-filter_complex", fc,
                 "-map", "[v]", "-frames:v", str(nf), "-r", str(FPS), *enc])
        parts.append((out, d))

    # captions from alignment: chunk each segment's say into <=2 lines of ~30 chars
    caps, kar = [], []
    for i, (a, b) in enumerate(offs[:-1]):
        text = m["tts_text"][a:b]
        words = [w for w in re.finditer(r"\S+", text) if w.group().strip(".…") or w.group() not in ("...", "…")]
        words = [w for w in words if w.group() not in ("...", "…")]
        # pack whole sentences into chunks of <= 2 caption lines; split long sentences by words
        sents, cur = [], []
        for w in words:
            cur.append(w)
            if re.search(r"[.!?…]$", w.group()):
                sents.append(cur); cur = []
        if cur:
            sents.append(cur)
        chunks, chunk = [], []
        fits = lambda ws: len(wrap(" ".join(x.group() for x in ws), 30)) <= 2
        for sn in sents:
            if chunk and fits(chunk + sn):
                chunk = chunk + sn; continue
            if chunk:
                chunks.append(chunk); chunk = []
            if fits(sn):
                chunk = sn
            else:
                part = []
                for w in sn:
                    if part and not fits(part + [w]):
                        chunks.append(part); part = [w]
                    else:
                        part.append(w)
                chunk = part
        if chunk:
            chunks.append(chunk)
        for c in chunks:
            ca, cb = a + c[0].start(), a + c[-1].end()
            s0 = film[i] + (t_first(ca, cb) - vo_src[i][0])
            s1 = film[i] + (t_last(ca, cb) - vo_src[i][0]) + 0.35
            caps.append((s0, s1, " ".join(x.group() for x in c).replace("...", "…")))
            low = i < len(plan) and any(x["kind"] == "split" for x in plan[i] or [])  # keep the faces of the lower half free
            kar.append(([(x.group(), film[i] + t_first(a + x.start(), a + x.end()) - vo_src[i][0]) for x in c], low))
    for k in range(len(caps) - 1):  # no overlap
        if caps[k][1] > caps[k + 1][0]:
            caps[k] = (caps[k][0], caps[k + 1][0] - 0.02, caps[k][2])

    inputs, fc, prev, off = [], [], "[0:v]", 0.0
    for p, d in parts:
        inputs += ["-i", p]
    for i in range(1, len(parts)):
        off += parts[i - 1][1] - X
        fc.append(f"{prev}[{i}:v]xfade=transition=fade:duration={X}:offset={off:.3f}[x{i}]")
        prev = f"[x{i}]"
    dt = []
    if m.get("karaoke"):
        ass = os.path.join(WD, "build", "caps.ass")
        karaoke_ass(ass, [(a, b, *w) for (a, b, _), w in zip(caps, kar)])
        dt.append(f"ass={ass}:fontsdir={os.path.join(HERE, 'fonts')}")
    for a, b, txt in ([] if m.get("karaoke") else caps):
        lines = wrap(txt, 30)
        for k, ln in enumerate(lines):
            y = 1440 + k * 74 - (len(lines) - 1) * 37
            dt.append(f"drawtext=fontfile={FONT_B}:text='{esc(ln)}':fontsize=56:fontcolor=white:"
                      f"box=1:boxcolor=black@0.42:boxborderw=14:shadowcolor=black@0.6:shadowx=0:shadowy=2:"
                      f"x=(w-text_w)/2:y={y}:enable='between(t,{a:.2f},{b:.2f})':"
                      f"alpha='min(1,min((t-{a:.2f})/0.2,({b:.2f}-t)/0.2))'")
    vchain = (",".join(dt) + ",") if dt else ""
    fc.append(f"{prev}{vchain}fade=t=in:st=0:d=0.8,fade=t=out:st={total - 1.2:.2f}:d=1.2[v]")

    ai = len(parts)
    inputs += ["-i", os.path.join(WD, "vo.mp3"), "-stream_loop", "-1", "-i",
               os.path.join(HERE, "music", f"{m.get('music', 'rise')}.mp3")]
    labs = []
    for k, ((s, e), at) in enumerate(zip(vo_src, film)):
        fc.append(f"[{ai}:a]atrim={s:.3f}:{e:.3f},asetpts=PTS-STARTPTS,afade=t=in:d=0.04,"
                  f"afade=t=out:st={max(0.0, e - s - 0.08):.3f}:d=0.08,adelay={int(at * 1000)}|{int(at * 1000)}[vo{k}]")
        labs.append(f"[vo{k}]")
    fc.append(f"{''.join(labs)}amix=inputs={len(labs)}:normalize=0,apad=whole_dur={total:.2f},volume=1.15[vo]")
    fc.append("[vo]asplit=2[vo1][vosc]")
    if music_offset >= 0:  # start part-way into the track
        mu_in = f"atrim={music_offset:.3f}:{music_offset + total:.2f},asetpts=PTS-STARTPTS,afade=t=in:d={0.8 if music_offset else 0.01}"
    else:  # hold the track back so its drop lands later
        dl = int(-music_offset * 1000)
        mu_in = f"atrim=0:{total + music_offset:.2f},asetpts=PTS-STARTPTS,adelay={dl}|{dl},apad=whole_dur={total:.2f}"
    fc.append(f"[{ai + 1}:a]{mu_in},volume=0.55,afade=t=out:st={total - 2.5:.2f}:d=2.5[mu]")
    fc.append("[mu][vosc]sidechaincompress=threshold=0.03:ratio=6:attack=30:release=450[duck]")
    fc.append(f"[vo1][duck]amix=inputs=2:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11,atrim=0:{total:.2f}[a]")
    with open(os.path.join(WD, "fc.txt"), "w") as f:
        f.write(";".join(fc))
    run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex_script", os.path.join(WD, "fc.txt"),
         "-map", "[v]", "-map", "[a]", "-t", f"{total:.2f}", "-c:v", "libx264", "-preset", "medium",
         "-crf", "23", "-maxrate", "7M", "-bufsize", "14M", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", os.path.join(WD, "out.mp4")])
    print(json.dumps({"total": round(total, 2), "shots": len(shots), "captions": len(caps)}))


if __name__ == "__main__":
    try:
        main()
    except (Exception, SystemExit) as e:
        if not json.load(open(os.path.join(WD, "manifest.json"))).get("plan"):
            raise
        import traceback
        traceback.print_exc()
        print(f"::warning::new film style failed ({e}); rendering the old style")
        main(style2=False)
