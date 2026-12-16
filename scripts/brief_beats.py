#!/usr/bin/env python3
"""Kallaway style: find the spoken key words of the brief voiceover and pick the presenter.

usage: brief_beats.py props.json props-k.json cues.txt
- transcribes public/vo.mp3 with faster-whisper (word timestamps)
- beatTimes = key words (numbers, long/capitalised words), at least 0.4 s apart
- presenter = discipline animal listening loop (downloaded by the workflow to public/loop.mp4)
- cues.txt = beat times in seconds, one per line (sound-effect pops)
If transcription fails, beatTimes is left empty and the scenes fall back to even spacing.
"""
import json, re, subprocess, sys

src, dst, cues_path = sys.argv[1:4]
p = json.load(open(src))

STOP = set("""the a an and or but of to in on at for with from into your you our this that these those is are was were be been
will can could would should it its as by not no so if then than there their they them we us just only about over more
el la los las un una y o de del en con por para que es son su sus tu tus""".split())

words = []
try:
    import numpy as np
    from faster_whisper import WhisperModel

    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", "public/vo.mp3", "-f", "s16le", "-ac", "1", "-ar", "16000", "-"],
                         capture_output=True, check=True).stdout
    audio = np.frombuffer(raw, np.int16).astype(np.float32) / 32768.0
    model = WhisperModel("small", device="cpu", compute_type="int8")
    segs, _ = model.transcribe(audio, word_timestamps=True, vad_filter=False, beam_size=1)
    words = [{"w": w.word.strip(), "s": round(w.start, 2)} for s in segs for w in (s.words or []) if w.word.strip()]
except Exception as e:  # never block a render on this
    print("beats: transcription failed:", e)

def key(w, prev):
    t = re.sub(r"[^\w$%]", "", w)
    if not t:
        return False
    if any(ch.isdigit() for ch in t):
        return True
    if t.lower() in STOP:
        return False
    if len(t) >= 6:
        return True
    return t[0].isupper() and not prev.endswith((".", "!", "?"))

beats, last, prev = [], -9.0, "."
for w in words:
    if key(w["w"], prev) and w["s"] - last >= 0.4:
        beats.append(w["s"])
        last = w["s"]
    prev = w["w"]

p["beatTimes"] = beats
p["words"] = words
loops = {"SWIM": "dolphin", "BIKE": "falcon", "RUN": "greyhound"}
p["presenterAnimal"] = loops.get(str(p.get("spotlightDisc", "")).upper(), "capybara")
p["presenter"] = "loop.mp4"
json.dump(p, open(dst, "w"), ensure_ascii=False)
open(cues_path, "w").write("\n".join(f"{b:.2f}" for b in beats))
dur = p.get("totalSec") or 1
print(f"beats: {len(words)} words, {len(beats)} key-word beats ({len(beats)/dur:.2f}/s), presenter {p['presenterAnimal']}")
