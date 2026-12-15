"""Add spoken word timings to a story reel props file (for karaoke subtitles).
Usage: python3 transcribe_words.py props.json out.json
Each scene's own voice file (public/vo-N.mp3) is transcribed with faster-whisper (word timestamps).
"""
import json, subprocess, sys
import numpy as np
from faster_whisper import WhisperModel

src, dst = sys.argv[1], sys.argv[2]
p = json.load(open(src))
model = WhisperModel("small", device="cpu", compute_type="int8")
for sc in p["scenes"]:
    # decode with ffmpeg ourselves (faster-whisper's PyAV path breaks on newer PyAV releases)
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", f"public/{sc['audio']}", "-f", "s16le", "-ac", "1", "-ar", "16000", "-"],
                         capture_output=True, check=True).stdout
    audio = np.frombuffer(raw, np.int16).astype(np.float32) / 32768.0
    segs, _ = model.transcribe(audio, word_timestamps=True, vad_filter=False, beam_size=1)
    sc["words"] = [{"w": w.word.strip(), "s": round(w.start, 2), "e": round(w.end, 2)} for s in segs for w in (s.words or []) if w.word.strip()]
p["subs"] = True
json.dump(p, open(dst, "w"), ensure_ascii=False)
print("words per scene:", [len(s["words"]) for s in p["scenes"]])
