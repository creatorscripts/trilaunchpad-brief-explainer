"""Add spoken word timings to a story reel props file (for karaoke subtitles).
Usage: python3 transcribe_words.py props.json out.json
Each scene's own voice file (public/vo-N.mp3) is transcribed with faster-whisper (word timestamps).
"""
import json, sys
from faster_whisper import WhisperModel

src, dst = sys.argv[1], sys.argv[2]
p = json.load(open(src))
model = WhisperModel("small", device="cpu", compute_type="int8")
for sc in p["scenes"]:
    segs, _ = model.transcribe(f"public/{sc['audio']}", word_timestamps=True, vad_filter=False, beam_size=1)
    sc["words"] = [{"w": w.word.strip(), "s": round(w.start, 2), "e": round(w.end, 2)} for s in segs for w in (s.words or []) if w.word.strip()]
p["subs"] = True
json.dump(p, open(dst, "w"), ensure_ascii=False)
print("words per scene:", [len(s["words"]) for s in p["scenes"]])
