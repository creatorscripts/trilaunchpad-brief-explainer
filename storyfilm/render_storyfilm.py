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


def main():
    m = json.load(open(os.path.join(WD, "manifest.json")))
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

    # visuals
    nclips, nphotos = int(m.get("clips", 0)), int(m.get("photos", 0))
    climax = int(m.get("climax", -1))
    hero = 0 if nphotos else None
    photo_pool = list(range(1, nphotos)) if nphotos > 1 else []
    clip_i, photo_i = 0, 0
    shots = []  # (kind, idx, start, end)
    for i, sg in enumerate(segs):
        v_start = 0.0 if i == 0 else film[i] - GAP * 0.5
        v_end = (film[i + 1] - GAP * 0.5) if i + 1 < len(segs) else card_start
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
                shots.append(("photo", hero, a, b, "slow"))
            elif v == "photo" and photo_pool:
                shots.append(("photo", photo_pool[photo_i % len(photo_pool)], a, b, "in"))
                photo_i += 1
            elif nclips:
                shots.append(("clip", clip_i % nclips, a, b, None))
                clip_i += 1
            elif nphotos:
                shots.append(("photo", (photo_i % nphotos), a, b, "in"))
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
        MAXSHIFT, MINSHOT = 0.4, 1.2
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
    last_photo = hero if hero is not None else None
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
        if kind == "clip":
            src = os.path.join(WD, f"clip{idx}.mp4")
            vf = (f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS},"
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
    caps = []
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
    for a, b, txt in caps:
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
    main()
