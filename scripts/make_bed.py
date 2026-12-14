"""Synthesize the brief explainer music bed + cut whooshes.
Usage: python3 make_bed.py out.wav total_frames cut_frames_csv [sync]

Default ("free"): steady 104 BPM grid, cuts fall wherever they fall.
"sync" (or env BED_SYNC=1): beat-synced bed. The tempo bends slightly per scene
(about 90-120 BPM) so every scene cut lands exactly on a beat: the cut gets a kick,
a chord change and the whoosh resolves on it. Cuts still come from the voiceover
pauses, so the voice timing never changes; only the music moves to meet it.
"""
import os, sys, wave
import numpy as np

out, total_frames, cuts = sys.argv[1], int(sys.argv[2]), [int(c) for c in sys.argv[3].split(",") if c.strip()]
SYNC = (len(sys.argv) > 4 and sys.argv[4] == "sync") or os.environ.get("BED_SYNC") == "1"
SR, FPS, BPM = 44100, 30, 104
dur = total_frames / FPS
n = int(SR * dur)
t = np.arange(n) / SR
mix = np.zeros(n)
beat = 60 / BPM
cut_s = [c / FPS for c in cuts]


def note(f):
    return 440 * 2 ** ((f - 69) / 12)


prog = [[57, 60, 64], [53, 57, 60], [48, 55, 60], [55, 59, 62]]  # Am - F - C - G

# ---------- beat grid ----------
if SYNC:
    # Each scene gets a whole number of beats; local tempo = scene length / beats.
    bounds = [0.0] + cut_s + [dur]
    beats, seg_of_beat = [], []
    for si in range(len(bounds) - 1):
        a, b = bounds[si], bounds[si + 1]
        k = max(2, round((b - a) / beat))
        for j in range(k):
            beats.append(a + j * (b - a) / k)
            seg_of_beat.append(si)
    beats.append(dur)
    seg_of_beat.append(len(bounds) - 2)
    # Chords: one per scene (the chord changes on every cut)
    chord_spans = [(bounds[i], bounds[i + 1], prog[i % 4]) for i in range(len(bounds) - 1)]
else:
    beats = list(np.arange(0, dur + beat, beat))
    seg_of_beat = [0] * len(beats)
    bar = beat * 4
    chord_spans = []
    i = 0
    while i * bar * 2 < dur:
        chord_spans.append((i * bar * 2, min(dur, (i + 1) * bar * 2), prog[i % 4]))
        i += 1

# ---------- warm pad + bass ----------
for a, b, chord in chord_spans:
    s, e = int(a * SR), min(n, int(b * SR))
    if s >= e:
        continue
    seg = t[s:e] - t[s]
    env = np.minimum(1, seg / 0.6) * np.minimum(1, (seg[-1] - seg + 1e-3) / 0.6)
    for m in chord:
        f = note(m)
        mix[s:e] += 0.05 * env * (np.sin(2 * np.pi * f * seg) + 0.3 * np.sin(2 * np.pi * f * 2.003 * seg))
    mix[s:e] += 0.08 * env * np.sin(2 * np.pi * note(chord[0] - 12) * seg)


def chord_at(x):
    for a, b, c in chord_spans:
        if a <= x < b:
            return c
    return chord_spans[-1][2]


def pluck(x, m):
    s = int(x * SR)
    L = int(0.35 * SR)
    seg = np.arange(max(0, min(L, n - s))) / SR
    if len(seg):
        mix[s:s + len(seg)] += 0.06 * np.exp(-seg * 9) * np.sin(2 * np.pi * note(m) * seg)


def kick(x, gain=0.35):
    s = int(x * SR)
    L = int(0.25 * SR)
    seg = np.arange(max(0, min(L, n - s))) / SR
    if len(seg):
        f = 110 * np.exp(-seg * 18) + 45
        mix[s:s + len(seg)] += gain * np.exp(-seg * 12) * np.sin(2 * np.pi * np.cumsum(f) / SR)


def hat(x):
    s = int(x * SR)
    L = int(0.05 * SR)
    seg = np.arange(max(0, min(L, n - s))) / SR
    if len(seg):
        mix[s:s + len(seg)] += 0.04 * np.exp(-seg * 80) * np.random.uniform(-1, 1, len(seg))


# ---------- arpeggio (8ths), kick + hat ----------
seg_start_idx = {}
for i, (x, si) in enumerate(zip(beats[:-1], seg_of_beat[:-1])):
    seg_start_idx.setdefault(si, i)
    nxt = beats[i + 1]
    c = chord_at(x)
    pluck(x, c[(2 * i) % 3] + 12)
    pluck((x + nxt) / 2, c[(2 * i + 1) % 3] + 12)
    if x < 1.2:
        continue
    # In sync mode count kicks from each scene start, so the cut beat always gets one.
    k = i - seg_start_idx[si] if SYNC else i
    if k % 2 == 0:
        kick(x)
    hat((x + nxt) / 2)

if SYNC:
    for c in cut_s:  # slightly heavier downbeat on every cut
        kick(c, 0.42)

# ---------- whoosh into each cut ----------
rng = np.random.default_rng(3)
for c in cut_s:
    # free: centred on the cut; sync: swells up and resolves exactly on the cut
    s, e = (int((c - 0.35) * SR), int((c + 0.2) * SR)) if not SYNC else (int((c - 0.5) * SR), int((c + 0.03) * SR))
    s, e = max(0, s), min(n, e)
    L = e - s
    if L <= 0:
        continue
    noise = np.convolve(rng.uniform(-1, 1, L), np.ones(12) / 12, mode="same")
    env = np.sin(np.linspace(0, np.pi, L)) ** 2 if not SYNC else np.linspace(0, 1, L) ** 2
    mix[s:e] += 0.22 * env * noise

# Fade in/out, normalize
fade = int(0.4 * SR)
mix[:fade] *= np.linspace(0, 1, fade)
mix[-int(1.2 * SR):] *= np.linspace(1, 0, int(1.2 * SR))
mix /= np.max(np.abs(mix)) * 1.15
pcm = (mix * 32767).astype(np.int16)
with wave.open(out, "w") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())

grid = np.array(beats)
off = [float(np.min(np.abs(grid - c))) * 1000 for c in cut_s]
tempos = []
if SYNC:
    b = [0.0] + cut_s + [dur]
    for i in range(len(b) - 1):
        k = max(2, round((b[i + 1] - b[i]) / beat))
        tempos.append(round(60 * k / (b[i + 1] - b[i])))
print("wrote", out, round(dur, 2), "s", "mode", "sync" if SYNC else "free",
      "| cut-to-beat offsets ms", [round(o) for o in off], ("| scene BPM " + str(tempos)) if SYNC else "")
