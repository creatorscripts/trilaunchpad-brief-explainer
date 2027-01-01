#!/usr/bin/env python3
"""The founder cartoon speaks his own lines in the race brief (ElevenLabs lip sync), checked and decided here. No person needed.

usage: host_lipsync.py            (after prepare_brief_flow.py; needs brief-flow-props.json and public/vo.mp3)
env:   LIPSYNC  address of Make scenario 5142457 (never print it)    RUN_KEY  ledger key of the race

1. Every scene with him gets its piece of the voice and a piece of his fixed 5 s clip for that pose (ping-pong when longer).
2. All pieces go out as one video plus one sound file, so one job is paid per try. MAX_TRIES jobs per video, MAX_SEC seconds per job.
3. The answer must pass: size and length, same person and same framing, face seen, mouth follows the voice. Else one more try.
4. No good answer = he stands there with his mouth closed (assets/brief-flow/host/closed) and the voice tells the story.
Writes public/bf/say<i>/000.webp..., updates brief-flow-props.json and writes host.env (HOST=synced|closed, HOST_NOTE).
"""
import json, math, os, re, shutil, subprocess, sys, tempfile, time, urllib.request
import cv2
import numpy as np

A, FPS, W, H = "assets/brief-flow/host", 24, 720, 1280
REPO = "creatorscripts/trilaunchpad-brief-explainer"
MAX_TRIES, MAX_SEC, MAX_TOTAL, WAIT = 2, 26.0, 38.2, 600  # MAX_TOTAL seconds over all tries = never above 10,600 credits; about 278 ElevenLabs credits per second of video
POSE = {"excited": "excited", "shocked": "shocked", "loop": "tips", "intrigued": "tips", "proud": "proud", "amused": "tips"}
META = json.load(open(f"{A}/host.json"))  # per pose: frames, head top and chin in the 1080x1920 frame

def run(*a, **k): return subprocess.run(a, check=True, capture_output=True, **k).stdout
def frames(f):
    p = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-i", f, "-vf", f"scale={W}:{H}", "-r", str(FPS), "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], stdout=subprocess.PIPE)
    while len(b := p.stdout.read(W * H * 3)) == W * H * 3: yield np.frombuffer(b, np.uint8).reshape(H, W, 3)
def clip(f): return list(frames(f))
def bounce(k, n): k %= 2 * n - 2; return k if k < n else 2 * n - 2 - k

def encode(it, out):
    p = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-an", "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
                          "-c:v", "libx264", "-crf", "14", "-preset", "fast", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-color_range", "tv", "-movflags", "+faststart", out], stdin=subprocess.PIPE)
    for f in it: p.stdin.write(f.tobytes())
    p.stdin.close(); assert p.wait() == 0, "encode failed"

# ---------- the check ----------
def envelope(wav, n):
    """loudness of the vowel band, one value per video frame"""
    r = np.frombuffer(run("ffmpeg", "-loglevel", "error", "-i", wav, "-f", "s16le", "-ac", "1", "-ar", "24000", "-"), np.int16).astype(float); r = np.pad(r, (200, max(0, n * 1000 - len(r)) + 1400)); w = np.hanning(1400); E = []
    fr = np.fft.rfftfreq(1400, 1 / 24000); band = (fr > 450) & (fr < 1100)
    for k in range(n): E.append((np.abs(np.fft.rfft(r[k * 1000:k * 1000 + 1400] * w)) ** 2)[band].sum())
    E = np.array(E); return np.clip(10 * np.log10(E / (E.max() + 1e-9) + 1e-9) + 40, 0, None)
z = lambda v: (v - v.mean()) / (v.std() + 1e-9)
def hp(x):
    s = np.convolve(np.pad(x, 1, "edge"), np.ones(3) / 3, "valid"); return s - np.convolve(np.pad(s, 12, "edge"), np.ones(25) / 25, "valid")
def best_lag(x, y):
    R = {L: float(np.corrcoef(x[max(0, -L):len(x) - max(0, L)], y[max(0, L):len(y) - max(0, -L)])[0, 1]) for L in range(-12, 13)}; b = max(R, key=R.get); return b, R[b], max(R[q] for q in (-2, -1, 0, 1, 2))
def lips(fs, parts):
    """lip opening and jaw drop per frame, measured with a face tracker"""
    import mediapipe as mp
    fm = mp.solutions.face_mesh.FaceMesh(static_image_mode=False, max_num_faces=1, refine_landmarks=True, min_detection_confidence=.3, min_tracking_confidence=.3); R = []
    for f in fs:
        r = fm.process(cv2.cvtColor(f[0:620, 60:660], cv2.COLOR_BGR2RGB))
        if not r.multi_face_landmarks: R.append((np.nan, np.nan)); continue
        L = np.array([(p.x * 600, p.y * 620) for p in r.multi_face_landmarks[0].landmark]); d = lambda a, b: np.hypot(*(L[a] - L[b])); s = d(10, 1); R.append((d(13, 14) / s, d(1, 152) / s))
    R = np.array(R); miss = float(np.isnan(R[:, 0]).mean())
    for q in (0, 1): R[:, q] = np.interp(np.arange(len(R)), np.nonzero(~np.isnan(R[:, q]))[0], R[~np.isnan(R[:, q]), q]) if miss < 1 else 0
    return R, miss
def judge(video, reel, sound, parts):
    """list of reasons to refuse; empty = good"""
    bad = []; j = json.loads(run("ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "json", video))["streams"][0]
    if j["width"] * 16 != j["height"] * 9 or j["height"] < 1200: bad.append(f"size {j['width']}x{j['height']}")
    n = parts[-1][1]; head, body, F = [], [], 0; small = []
    for a, b in zip(frames(video), frames(reel)):
        d = np.abs(cv2.GaussianBlur(a, (0, 0), 2).astype(np.int16) - cv2.GaussianBlur(b, (0, 0), 2)).max(2); head.append(d[60:300, 200:520].mean()); body.append(d[620:1250].mean()); F += 1; small.append(a)
    if abs(F - n) > 3: return bad + [f"length {F} frames, expected {n}"], {}
    hd, bd = float(np.percentile(head, 95)), float(np.percentile(body, 95))
    if hd > 16: bad.append(f"head or eyes changed ({hd:.1f})")
    if bd > 9: bad.append(f"body or framing changed ({bd:.1f})")
    R, miss = lips(small, parts); m = len(R); E = envelope(sound, m)
    if miss > .05: bad.append(f"face not seen in {miss:.0%} of the frames")
    cut = lambda v: np.concatenate([z(hp(v[a:min(b, m)])) for a, b in parts]); e, s = cut(E), z(cut(R[:, 0]) + cut(R[:, 1])); lag, top, near = best_lag(e, s)
    if near < .33 or abs(lag) > 3: bad.append(f"mouth does not follow the voice (match {near:.2f}, best at {lag:+d} frames)")
    per = []
    for a, b in parts:
        b = min(b, m)
        if b - a >= 60: per.append(round(best_lag(e[a:b], s[a:b])[2], 2))
    if per and min(per) < .15: bad.append(f"one scene is out of sync {per}")
    return bad, dict(head=round(hd, 1), body=round(bd, 1), sync=round(near, 2), lag=lag, scenes=per)

# ---------- Make / ElevenLabs ----------
def ask(**k):
    """Make answers in JSON; anything else means it refused (race not rendering, two tries used)"""
    r = urllib.request.Request(os.environ["LIPSYNC"], json.dumps({"run_key": os.environ["RUN_KEY"], "video_url": "", "audio_url": "", "lipsync_id": "", **k}).encode(), {"Content-Type": "application/json", "User-Agent": "trilaunchpad-render"})
    try:
        t = urllib.request.urlopen(r, timeout=90).read().decode(); return json.loads(t) if t.startswith("{") else dict(ok="no", why="Make refused the job")
    except Exception as x: return dict(ok="no", why=f"Make not reachable ({type(x).__name__})")
def upload(*files):
    """one commit without history on the branch lipsync-jobs: public at once, never on the website, replaced every time"""
    env = {**os.environ, "GIT_INDEX_FILE": tempfile.mktemp(), "GIT_AUTHOR_NAME": "brief-explainer-bot", "GIT_COMMITTER_NAME": "brief-explainer-bot", "GIT_AUTHOR_EMAIL": "brief-explainer-bot@users.noreply.github.com", "GIT_COMMITTER_EMAIL": "brief-explainer-bot@users.noreply.github.com"}
    for f in files: run("git", "update-index", "--add", "--cacheinfo", f"100644,{run('git', 'hash-object', '-w', f).decode().strip()},{os.path.basename(f)}", env=env)
    c = run("git", "commit-tree", run("git", "write-tree", env=env).decode().strip(), "-m", "lip sync job", env=env).decode().strip(); run("git", "push", "-q", "-f", "origin", f"{c}:refs/heads/lipsync-jobs")
    return [f"https://raw.githubusercontent.com/{REPO}/{c}/{os.path.basename(f)}" for f in files]
def synced(video_url, audio_url, out):
    r = ask(action="create", video_url=video_url, audio_url=audio_url)
    if r.get("ok") != "yes" or not r.get("lipsync_id"): return r.get("why") or "no job id"
    t0, job, misses = time.time(), r["lipsync_id"], 0
    while time.time() - t0 < WAIT:
        time.sleep(12); r = ask(action="get", lipsync_id=job); st = r.get("status")
        if r.get("ok") != "yes":
            misses += 1
            if misses > 5: return r.get("why") or "no answer"
        elif st == "completed" and r.get("url"):
            print(f"::add-mask::{r['url']}"); urllib.request.urlretrieve(r["url"], out); return None
        elif st in ("failed", "rejected"): return f"ElevenLabs: {st} {r.get('error') or ''}".strip()
    return "ElevenLabs took too long"

# ---------- cut-out frames ----------
_m = {}
def matte(pose):
    if pose not in _m: q = np.load(f"{A}/{pose}.npz"); _m.clear(); _m[pose] = (q["k"], q["m"])
    return _m[pose]
def cutout(pose, k, f):
    ks, M = matte(pose); b = int(np.searchsorted(ks, k)); a = b if ks[b] == k else b - 1; q = 0 if a == b else (k - ks[a]) / (ks[b] - ks[a])
    m = M[a].astype(np.float32) * (1 - q) + M[b].astype(np.float32) * q; m = cv2.resize(m, (1080, 1920), interpolation=cv2.INTER_CUBIC); m = cv2.erode(np.clip((m - 40) * 1.3, 0, 255).astype(np.uint8), np.ones((3, 3), np.uint8))
    f = cv2.resize(f, (1080, 1920), interpolation=cv2.INTER_CUBIC); rim = (cv2.erode(m[:800], np.ones((25, 25), np.uint8)) < 250) & (m[:800] > 0); top = f[:800]; r = top[:, :, 2].astype(np.int16) + 8
    for q in (0, 1): top[:, :, q] = np.where(rim, np.minimum(top[:, :, q], np.clip(r, 0, 255)), top[:, :, q])  # no teal glow from the old background around head and beard
    return np.dstack([f, m])
def folder(s, i, n, pose, talking):
    s["presenter"] = dict(dir=f"bf/say{i}", n=n, synced=talking, top=META[pose]["top"], chin=META[pose]["chin"])
def fresh(i): d = f"public/bf/say{i}"; shutil.rmtree(d, ignore_errors=True); os.makedirs(d); return d
save = lambda d, n, a: cv2.imwrite(f"{d}/{n:03d}.webp", a, [cv2.IMWRITE_WEBP_QUALITY, 88])
def write(s, i, pose, ids, fs):
    d = fresh(i)
    for n, (k, f) in enumerate(zip(ids, fs)): save(d, n, cutout(pose, k, f.copy()))
    folder(s, i, n + 1, pose, True)
def quiet(s, i, pose):
    """mouth closed, gentle movement"""
    d, a = fresh(i), cv2.imread(f"{A}/closed/{pose}.webp", cv2.IMREAD_UNCHANGED)
    for k in range(48):
        q = k / 47; M = cv2.getRotationMatrix2D((540, 1700), math.sin(q * math.pi * 2) * 1.2, 1 + 0.006 * math.sin(q * math.pi * 4)); M[1, 2] -= abs(math.sin(q * math.pi * 3)) * 9
        save(d, k, cv2.warpAffine(a, M, (1080, 1920), flags=cv2.INTER_CUBIC, borderValue=(0, 0, 0, 0)))
    folder(s, i, 48, pose, False)

def main():
    P = json.load(open("brief-flow-props.json")); S = [(i, s, POSE[s["presenter"]["dir"].split("/")[1]]) for i, s in enumerate(P["scenes"]) if s.get("presenter")]; plan, t = [], 0
    for i, s, pose in S:  # a little longer than the scene, for the moment it leaves the screen
        n = math.ceil((min(s["e"] + .45, P["total"]) - s["s"]) * FPS)
        if t + n > MAX_SEC * FPS: break
        plan.append((i, s, pose, n, [bounce(k, META[pose]["n"]) for k in range(n)])); t += n
    w = tempfile.mkdtemp(); reel, sound, parts, c = f"{w}/host.mp4", f"{w}/host.mp3", [], 0
    for *_, n, _ids in plan: parts.append((c, c + n)); c += n
    def feed():
        for _, _, pose, _, ids in plan:
            F = clip(f"{A}/{pose}.mp4")
            for k in ids: yield F[k]
    note, ok = "", False
    try:
        if not os.environ.get("LIPSYNC"): raise RuntimeError("no lip sync address in the payload")
        encode(feed(), reel); f = "".join(f"[0:a]atrim={s['s']:.3f}:{s['s'] + n / FPS:.3f},asetpts=PTS-STARTPTS,apad=whole_dur={n / FPS:.4f}[a{k}];" for k, (_, s, _, n, _) in enumerate(plan))
        run("ffmpeg", "-loglevel", "error", "-y", "-i", "public/vo.mp3", "-filter_complex", f + "".join(f"[a{k}]" for k in range(len(plan))) + f"concat=n={len(plan)}:v=0:a=1,atrim=0:{c / FPS - .08:.3f}[o]", "-map", "[o]", "-ac", "1", "-ar", "44100", "-b:a", "192k", sound)
        urls = upload(reel, sound); print(f"lip sync: {len(plan)} scenes, {c / FPS:.1f} s, about {c / FPS * 278:.0f} credits per try")
        for go in range(1, min(MAX_TRIES, int(MAX_TOTAL / (c / FPS))) + 1):
            out = f"{w}/try{go}.mp4"; why = synced(*urls, out)
            if why: note = why; print(f"try {go}: {why}"); continue
            bad, q = judge(out, reel, sound, parts); print(f"try {go}: {'GOOD' if not bad else 'REFUSED: ' + '; '.join(bad)} {q}")
            if not bad: ok, note = True, f"voice match {q['sync']}, try {go}"; break
            note = "; ".join(bad)
    except Exception as x: note = f"{type(x).__name__}: {x}"[:200]; print("lip sync stopped:", note)
    done = set()
    if ok:
        it = frames(out); last = None
        for i, s, pose, n, ids in plan:
            fs = []
            for _ in range(n): last = next(it, last); fs.append(last)
            write(s, i, pose, ids, fs); done.add(i)
    for i, s, pose in S:
        if i in done: continue
        quiet(s, i, pose)
    json.dump(P, open("brief-flow-props.json", "w"), ensure_ascii=False)
    note = re.sub(r"https?://\S+", "", note); note = re.sub(r"[^A-Za-z0-9 .,:;()%+\-]", "", note)[:160]; open("host.env", "w").write(f"HOST={'synced' if ok else 'closed'}\nHOST_NOTE={note}\n"); print("HOST", "synced" if ok else "closed", "|", note)

if __name__ == "__main__": main()
