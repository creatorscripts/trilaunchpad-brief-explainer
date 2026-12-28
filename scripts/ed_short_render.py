#!/usr/bin/env python3
"""Emprendedor Characters, short format: one clip per spoken line, one voice pass, word-timed captions.
Input: ed-payload.json {run_key, shots:[{clip, image, audio, words:[[word,start,end],...]}]}
Output: argv[2]. Clips shorter than their line are slowed to fit, never looped. No clip = still image, slow zoom."""
import json, os, re, shutil, subprocess, sys
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1080, 1920, 30
PAUSE, TAIL, CAP_Y = 0.25, 1.0, 1395
FONT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts", "Poppins-Bold.ttf")
WORK = "ed-work"
SHORT = {"a", "de", "la", "el", "y", "su", "se", "le", "con", "en", "un", "una", "por", "los", "las", "para", "como", "del", "al", "que", "sus"}


def run(cmd):
    subprocess.run(cmd, check=True)


def fetch(url, dst):
    if os.path.exists(url):
        shutil.copy(url, dst)
    else:
        if not url.startswith("https://"):
            raise SystemExit("bad url for " + dst)
        run(["curl", "-fsSL", "--retry", "4", "--retry-all-errors", "-m", "180", "-o", dst, url])


def probe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path], capture_output=True, text=True, check=True)
    return float(r.stdout.strip())


def chunks(ws):
    out, cur = [], []
    for w in ws:
        text = " ".join(x[0] for x in cur + [w])
        if cur and (len(text) > 20 or len(cur) >= 4 or cur[-1][0][-1] in ",.?!;:"):
            carry = []
            while len(cur) > 1 and cur[-1][0].lower() in SHORT:
                carry.insert(0, cur.pop())
            out.append(cur)
            cur = carry
        cur.append(w)
    return out + [cur]


def caption(text, path):
    size = 84
    while True:
        font = ImageFont.truetype(FONT, size)
        x0, _, x1, _ = font.getbbox(text)
        if x1 - x0 < 920 or size <= 40:
            break
        size -= 2
    im = Image.new("RGBA", (W, 200), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((W / 2, 125), text, font=font, anchor="ms", fill="white", stroke_width=10, stroke_fill=(23, 18, 41))
    im.save(path)


def main():
    shots = json.load(open(sys.argv[1]))["shots"]
    out = sys.argv[2]
    if len(shots) < 4:
        raise SystemExit("too few shots")
    os.makedirs(WORK, exist_ok=True)
    inputs, graph, caps, t = [], [], [], 0.0
    for i, s in enumerate(shots):
        words = s["words"]
        voice = words[-1][2]
        d = round((voice + (TAIL if i == len(shots) - 1 else PAUSE)) * FPS) / FPS
        fetch(s["audio"], f"{WORK}/a{i}.mp3")
        clip = s.get("clip") or ""
        if clip:
            try:
                fetch(clip, f"{WORK}/v{i}.mp4")
                length = probe(f"{WORK}/v{i}.mp4")
            except subprocess.CalledProcessError:
                clip = ""
        if clip:
            k = max(1.0, d / max(length - 0.05, 0.5))
            inputs += ["-i", f"{WORK}/v{i}.mp4"]
            v = f"setpts=(PTS-STARTPTS)*{k:.5f},fps={FPS},scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={W}:{H},tpad=stop_mode=clone:stop_duration=1,trim=0:{d:.4f},setpts=PTS-STARTPTS"
        else:
            fetch(s["image"], f"{WORK}/i{i}.png")
            inputs += ["-i", f"{WORK}/i{i}.png"]
            v = f"scale={2*W}:{2*H}:force_original_aspect_ratio=increase,crop={2*W}:{2*H},zoompan=z='1+0.0006*on':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d={round(d*FPS)}:s={W}x{H}:fps={FPS},trim=0:{d:.4f},setpts=PTS-STARTPTS"
        inputs += ["-i", f"{WORK}/a{i}.mp3"]
        graph.append(f"[{2*i}:v]{v},setsar=1,format=yuv420p[v{i}]")
        graph.append(f"[{2*i+1}:a]aresample=48000,aformat=channel_layouts=stereo,apad,atrim=0:{d:.4f},asetpts=PTS-STARTPTS[a{i}]")
        g = chunks(words)
        for n, c in enumerate(g):
            end = g[n + 1][0][1] if n + 1 < len(g) else min(voice + 0.2, d)
            text = " ".join(w[0] for w in c)
            path = f"{WORK}/c{len(caps)}.png"
            caption(text, path)
            caps.append((path, t + c[0][1], t + end))
        print(i + 1, "clip" if clip else "STILL", round(d, 2), [" ".join(w[0] for w in c) for c in g], flush=True)
        t += d
    n = len(shots)
    graph.append("".join(f"[v{i}][a{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=1[b0][au]")
    for k, (path, a, b) in enumerate(caps):
        inputs += ["-i", path]
        graph.append(f"[b{k}][{2*n+k}:v]overlay=0:{CAP_Y}:enable='gte(t,{a:.3f})*lt(t,{b:.3f})'[b{k+1}]")
    run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", ";".join(graph), "-map", f"[b{len(caps)}]", "-map", "[au]",
         "-c:v", "libx264", "-crf", "20", "-preset", "medium", "-pix_fmt", "yuv420p", "-c:a", "pcm_s16le", f"{WORK}/raw.mov"])
    r = subprocess.run(["ffmpeg", "-i", f"{WORK}/raw.mov", "-vn", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"], capture_output=True, text=True).stderr
    m = json.loads(r[r.rindex("{"):r.rindex("}") + 1])
    run(["ffmpeg", "-v", "error", "-y", "-i", f"{WORK}/raw.mov", "-af",
         f"loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true",
         "-ar", "48000", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out])
    if abs(probe(out) - t) > 0.5:
        raise SystemExit("length check failed")
    print("total", round(t, 2))


if __name__ == "__main__":
    main()
