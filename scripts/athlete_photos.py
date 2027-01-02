"""Real athlete photos in the blog reels.

Francisco chooses every photo: he adds a row in the sheet "Athlete photos" (athlete, link, photographer, licence). Make sends the rows as
payload.opts.photos, one per line: athlete|link|photographer|licence. Nothing is searched for or picked automatically.

- A photo is only used on a shot whose narration names that athlete (never the opening shot, never in a calm story).
- Wikimedia Commons: author and licence are read from the file page itself. Allowed: public domain, CC0, CC BY.
  Share-alike, non-commercial and no-derivatives are refused. Other links need a photographer and a licence in the sheet.
- The photo is cropped and nothing else: no AI clip, no cut-out, no retouching.
- photo-credits.txt goes to the YouTube and Instagram description. No credit = the photo is not used.
"""
import hashlib, html, json, os, re, time, unicodedata, urllib.parse, urllib.request
from PIL import Image

UA = {"User-Agent": "TriLaunchpad-video/1.0 (https://triathlon.mx)"}
MAX = 3
n = lambda s: re.sub(r"[^a-z0-9 ]", " ", "".join(c for c in unicodedata.normalize("NFD", str(s).lower()) if not unicodedata.combining(c))).split()
text = lambda s: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", str(s or "")))).strip()


def fetch(u, tries=4):
    for k in range(tries):
        try: return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60).read()
        except Exception as e:
            err = e; time.sleep(3 * (k + 1))
    raise err


def licence_ok(s):
    s = str(s).lower().replace("-", " ")
    if re.search(r"\b(nc|nd|sa)\b|share ?alike|non ?commercial|no ?deriv|gfdl|fair use|all rights", s): return False
    return bool(re.search(r"\bcc ?0\b|cc zero|public domain|\bpd\b|\bcc by\b|\bown\b|permission", s))


def commons(link):
    """-> (image address, author, licence, short page link), or None when the link is not a Commons file page"""
    m = re.match(r"https?://commons\.(?:m\.)?wikimedia\.org/wiki/(File:[^?#]+)", link)
    if not m: return None
    q = urllib.parse.urlencode(dict(action="query", format="json", titles=urllib.parse.unquote(m.group(1)).replace("_", " "), prop="imageinfo", iiprop="url|size|mime|extmetadata", iiurlwidth=1920))
    pg = next(iter(json.loads(fetch("https://commons.wikimedia.org/w/api.php?" + q))["query"]["pages"].values()))
    if "imageinfo" not in pg: raise ValueError("file page not found")
    i = pg["imageinfo"][0]; x = i.get("extmetadata") or {}; g = lambda k: text((x.get(k) or {}).get("value"))
    if not str(i.get("mime")).startswith("image/"): raise ValueError("not a picture")
    return i.get("thumburl") or i["url"], g("Artist") or g("Credit"), g("LicenseShortName"), f"https://commons.wikimedia.org/?curid={pg['pageid']}"


def rows(raw):
    out = []
    for l in str(raw or "").splitlines():
        c = [x.strip() for x in l.split("|")] + [""] * 4
        if len(n(c[0])) >= 2 and re.match(r"https?://", c[1]): out.append(c[:4])
    return out


def names(line, who, others):
    """does the line name this athlete? Full name, or the last name when no other athlete in the sheet shares it"""
    L, w = " ".join(n(line)), n(who)
    if f" {' '.join(w)} " in f" {L} ": return True
    return len(w[-1]) > 3 and sum(n(o)[-1] == w[-1] for o in others) == 1 and bool(re.search(rf"\b{re.escape(w[-1])}s?\b", L))


def load(row, out):
    """download and check one photo -> (path, credit)"""
    who, link, by, lic = row; c = commons(link)
    src, by, lic, page = c if c else (link, by, lic, "")
    if not licence_ok(lic): raise ValueError(f"licence not allowed: {lic or 'none given'}")
    free = bool(re.search(r"cc ?0|cc zero|public domain|\bpd\b", lic.lower()))
    if not by and not free: raise ValueError("no photographer")
    dest = f"{out}/ph_{hashlib.md5(link.encode()).hexdigest()[:10]}.img"
    if not os.path.exists(dest):
        b = fetch(src); open(dest + ".part", "wb").write(b); Image.open(dest + ".part").verify(); os.replace(dest + ".part", dest)
    w, h = Image.open(dest).size
    if h < 900 or min(w, h * 9 / 16) < 540: raise ValueError(f"too small: {w}x{h}")
    return dest, " ".join(f"{who}: photo by {by or 'unknown'}, {lic}, cropped. {page}".split()).replace("<", "").replace(">", "")[:220]


def choose(raw, beats, types, total, calm, out):
    """-> {shot index: path}, [credits]. beats: {1: line}, types: {1: scene type}"""
    R = rows(raw); use, cred = {}, []
    if not R or calm: return use, cred
    who = list({r[0].lower(): r[0] for r in R}.values()); done = set()
    for i in range(1, total):
        if len(use) >= MAX: break
        if i - 1 in use or (types.get(i + 1) or "photo") not in ("photo", "number"): continue  # never two in a row
        for r in R:
            if r[1] in done or not names(beats.get(i + 1, ""), r[0], who): continue
            done.add(r[1])
            try: use[i], c = load(r, out)
            except Exception as e: print(f"   athlete photo not used ({r[0]}): {str(e)[:120]}"); continue
            cred.append(c); print(f"   {i+1}: real photo of {r[0]}"); break
    return use, cred
