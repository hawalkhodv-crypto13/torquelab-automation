"""TorqueLab v0.1: local, private-only Shorts production."""
from __future__ import annotations
import argparse
import datetime as dt
import hashlib
import html
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
import textwrap
import urllib.parse
import urllib.request
import wave
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
CATEGORIES = ("facts", "comparison", "engineering", "history", "news")
LICENSES = {
    "CC0": "https://creativecommons.org/publicdomain/zero/1.0/",
    "CC BY 4.0": "https://creativecommons.org/licenses/by/4.0/",
    "Public domain": "https://creativecommons.org/publicdomain/mark/1.0/",
    "Owned": "",
}
ID = re.compile(r"[a-z0-9][a-z0-9-]{2,79}\Z")
SCOPES = ["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube.readonly"]
MAX_ASSET = 25 * 1024 * 1024


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def write_json(path, value):
    path = Path(path)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def today():
    return dt.datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat()


def https(url):
    try:
        p = urllib.parse.urlsplit(url)
        return p.scheme == "https" and bool(p.hostname) and not p.username and not p.password
    except (TypeError, ValueError):
        return False


def field(obj, key, maximum=1000):
    v = obj.get(key)
    require(isinstance(v, str) and 0 < len(v.strip()) <= maximum, f"Invalid {key}")
    return v.strip()


def topic_key(topic):
    return " ".join(re.findall(r"\w+", topic.casefold()))


def validate_video(v, demo=False):
    require(bool(ID.fullmatch(field(v, "id", 80))), "Unsafe video ID")
    require(v.get("category") in CATEGORIES, "Unknown category")
    field(v, "topic", 180)
    field(v, "title", 95)
    field(v, "description", 2500)
    require(isinstance(v.get("hashtags"), list) and len(v["hashtags"]) <= 8 and
            all(isinstance(t, str) and re.fullmatch(r"#[A-Za-z0-9_]{1,40}", t) for t in v["hashtags"]), "Invalid hashtags")
    require(type(v.get("made_for_kids")) is bool, "Explicit audience classification required")
    if not demo:
        require(v.get("facts_reviewed") is True, "Facts not reviewed")
        sources = v.get("sources", [])
        require(isinstance(sources, list) and len(sources) >= 2, "At least two factual sources required")
        for s in sources:
            require(https(field(s, "url")), "Invalid factual source URL")
            field(s, "claim", 500)
        require(len({s["url"] for s in sources}) >= 2, "Distinct factual sources required")
    scenes = v.get("scenes")
    require(isinstance(scenes, list) and 3 <= len(scenes) <= 8, "Use 3–8 scenes")
    words = 0
    for s in scenes:
        narration = field(s, "narration", 550)
        words += len(narration.split())
        require(s.get("visual_reviewed") is True, "Visual relevance/rights not reviewed")
        a = s.get("asset", {})
        if a.get("type") == "commons":
            require(field(a, "file", 250).startswith("File:"), "Exact Commons File: title required")
        elif a.get("type") == "local":
            field(a, "path", 250)
            require(a.get("license") in LICENSES, "Unsupported local license")
            field(a, "author", 250)
            require(a["license"] == "Owned" or https(field(a, "source")), "Local license source required")
        else:
            raise ValueError("Unsupported asset type")
    require(55 <= words <= 125, f"Narration must be 55–125 words (got {words})")


def validate_batch(batch):
    date = field(batch, "date", 10)
    require(dt.date.fromisoformat(date).isoformat() == date, "Use YYYY-MM-DD date")
    videos = batch.get("videos")
    require(isinstance(videos, list) and len(videos) == 5, "Exactly five videos required")
    for v in videos:
        validate_video(v)
    require({v["category"] for v in videos} == set(CATEGORIES), "One video per category required")
    require(len({v["id"] for v in videos}) == 5, "Duplicate video IDs")
    require(len({topic_key(v["topic"]) for v in videos}) == 5, "Duplicate topics")
    return date, videos


def run(args, cwd=None):
    subprocess.run([str(a) for a in args], cwd=cwd, check=True, timeout=900,
                   stdin=subprocess.DEVNULL)


def ffmpeg(args, cwd=None):
    run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *args], cwd)


def probe(path):
    p = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format",
                        "-of", "json", str(path)], check=True, capture_output=True, timeout=60)
    return json.loads(p.stdout)


def wav_duration(path):
    with wave.open(str(path), "rb") as w:
        return w.getnframes() / w.getframerate()


def phrases(text):
    # Short caption units aligned to actual individually synthesized audio.
    result = []
    for sentence in re.split(r"(?<=[.!?])\s+", text.strip()):
        words = sentence.split()
        while words:
            n = min(10, len(words))
            result.append(" ".join(words[:n]))
            words = words[n:]
    return result


def speak(text, directory, engine):
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "speech.txt").write_text(text, encoding="utf-8")
    if engine == "sapi":
        run(["powershell.exe", "-NoProfile", "-NonInteractive", "-File",
             ROOT / "scripts" / "speak.ps1", directory / "speech.txt", directory / "raw.wav"])
    elif engine == "flite":
        ffmpeg(["-f", "lavfi", "-i", "flite=textfile=speech.txt:voice=slt", "raw.wav"], directory)
    else:
        raise ValueError("Unknown TTS engine")
    ffmpeg(["-i", directory / "raw.wav", "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le",
            directory / "speech.wav"])
    return directory / "speech.wav"


def plain(value):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]*>", "", value))).strip()


def fetch(url, agent, host, limit=MAX_ASSET):
    require(https(url) and urllib.parse.urlsplit(url).hostname == host, "Unapproved download host")
    request = urllib.request.Request(url, headers={"User-Agent": agent})
    with urllib.request.urlopen(request, timeout=30) as response:
        require(urllib.parse.urlsplit(response.geturl()).hostname == host, "Unexpected redirect")
        data = response.read(limit + 1)
    require(len(data) <= limit, "Asset exceeds size limit")
    return data


def commons_asset(asset, directory, agent):
    query = urllib.parse.urlencode({"action": "query", "format": "json", "titles": asset["file"],
        "prop": "imageinfo", "iiprop": "url|mime|extmetadata", "iiurlwidth": "1600"})
    raw = json.loads(fetch("https://commons.wikimedia.org/w/api.php?" + query,
                           agent, "commons.wikimedia.org", 2_000_000))
    page = next(iter(raw["query"]["pages"].values()))
    info = page["imageinfo"][0]
    metadata = info["extmetadata"]
    license_name = metadata.get("LicenseShortName", {}).get("value", "")
    license_url = metadata.get("LicenseUrl", {}).get("value", "")
    # Strict allowlist: no NC, ND, SA, unknown or ambiguous claims.
    require(license_name in ("CC0", "CC BY 4.0", "Public domain"), f"Unsupported Commons license {license_name}")
    if license_name != "Public domain":
        require(license_url.rstrip("/") == LICENSES[license_name].rstrip("/"), "License URL mismatch")
    author = plain(metadata.get("Artist", {}).get("value", ""))
    require(bool(author), "Missing author")
    require(info.get("mime") in ("image/jpeg", "image/png"), "Only JPEG/PNG supported")
    require(not plain(metadata.get("Restrictions", {}).get("value", "")), "Additional rights restrictions")
    url = info.get("thumburl") or info["url"]
    path = directory / ("asset.jpg" if info["mime"] == "image/jpeg" else "asset.png")
    path.write_bytes(fetch(url, agent, "upload.wikimedia.org"))
    return path, {"author": author, "license": license_name, "license_url": LICENSES[license_name],
                  "source": info["descriptionurl"], "changes": "resized, framed, captioned"}


def resolve_asset(asset, directory, assets_root, agent):
    if asset["type"] == "commons":
        return commons_asset(asset, directory, agent)
    root = Path(assets_root).resolve()
    path = (root / asset["path"]).resolve()
    require(path.is_relative_to(root) and path.is_file(), "Local asset missing or outside assets directory")
    require(path.suffix.lower() in (".jpg", ".jpeg", ".png", ".ppm"), "Unsupported local image")
    require(path.stat().st_size <= MAX_ASSET, "Local image too large")
    return path, {"author": asset["author"], "license": asset["license"],
                  "license_url": LICENSES[asset["license"]], "source": asset.get("source", "Owned original"),
                  "changes": "resized, framed, captioned"}


def file_sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def srt_time(seconds):
    ms = round(seconds * 1000)
    return f"{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02},{ms%1000:03}"


def ass_time(seconds):
    cs = round(seconds * 100)
    return f"{cs//360000}:{cs//6000%60:02}:{cs//100%60:02}.{cs%100:02}"


def ass_text(text):
    return text.replace("\\", "/").replace("{", "(").replace("}", ")")


def write_ass(path, cues, duration):
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Caption,Arial,67,&H00FFFFFF,&H00FFFFFF,&H00101316,&H80000000,-1,0,0,0,100,100,0,0,1,5,2,2,155,155,315,1
Style: Brand,Arial,44,&H00FFFFFF,&H00FFFFFF,&H00101316,&H80000000,-1,0,0,0,100,100,0,0,1,3,1,8,100,100,120,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [header, f"Dialogue: 0,0:00:00.00,{ass_time(duration)},Brand,,0,0,0,,TORQUELAB"]
    for start, end, text in cues:
        wrapped = r"\N".join(ass_text(x) for x in textwrap.wrap(text, width=25))
        lines.append(f"Dialogue: 0,{ass_time(start)},{ass_time(end)},Caption,,0,0,0,,{wrapped}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def render(v, output, assets_root, agent, engine, demo=False):
    validate_video(v, demo)
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    credits = []
    parts = []
    all_cues = []
    offset = 0.0
    for i, scene in enumerate(v["scenes"]):
        work = output / f"scene-{i:02}"
        work.mkdir(exist_ok=True)
        image, credit = resolve_asset(scene["asset"], work, assets_root, agent)
        credits.append(credit)
        cues, elapsed = [], 0.0
        with wave.open(str(work / "voice.wav"), "wb") as merged:
            merged.setparams((1, 2, 48000, 0, "NONE", "not compressed"))
            for j, phrase in enumerate(phrases(scene["narration"])):
                wav = speak(phrase, work / f"phrase-{j:02}", engine)
                with wave.open(str(wav), "rb") as source:
                    merged.writeframes(source.readframes(source.getnframes()))
                duration = wav_duration(wav)
                cues.append((elapsed, elapsed + duration, phrase))
                all_cues.append((offset + elapsed, offset + elapsed + duration, phrase))
                elapsed += duration
        offset += elapsed
        write_ass(work / "captions.ass", cues, elapsed)
        # Contain artwork instead of cropping it; keep text clear of Shorts chrome.
        ffmpeg(["-loop", "1", "-framerate", "30", "-i", image, "-i", "voice.wav",
                "-vf", "scale=1080:1220:force_original_aspect_ratio=decrease:force_divisible_by=2,"
                       "pad=1080:1920:(ow-iw)/2:(oh-ih)/2-100:color=0x101316,setsar=1,ass=captions.ass",
                "-t", f"{elapsed:.6f}", "-c:v", "libx264", "-preset", "veryfast", "-threads", "4",
                "-crf", "22", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k",
                "-ar", "48000", "-ac", "1", "clip.mp4"], work)
        parts.append(f"file 'scene-{i:02}/clip.mp4'")
    require(30 <= offset <= 50, f"Measured voice duration {offset:.1f}s outside 30–50s; revise script")
    (output / "concat.txt").write_text("\n".join(parts) + "\n", encoding="ascii")
    ffmpeg(["-f", "concat", "-safe", "1", "-i", "concat.txt", "-c", "copy",
            "-movflags", "+faststart", "short.mp4"], output)
    # Preserve a transcript and a machine-readable license/claim record.
    check_video(output / "short.mp4")
    (output / "captions.srt").write_text("\n\n".join(
        f"{i}\n{srt_time(start)} --> {srt_time(end)}\n{text}"
        for i, (start, end, text) in enumerate(all_cues, 1)) + "\n", encoding="utf-8")
    write_json(output / "manifest.json", {"video": v, "duration": offset, "demo": demo,
                                         "credits": credits, "captions": all_cues,
                                         "video_sha256": file_sha(output / "short.mp4")})
    return output / "short.mp4"


def check_video(path):
    p = probe(path)
    video = next((s for s in p["streams"] if s["codec_type"] == "video"), {})
    audio = next((s for s in p["streams"] if s["codec_type"] == "audio"), {})
    require((video.get("width"), video.get("height")) == (1080, 1920), "Invalid resolution")
    require(video.get("codec_name") == "h264" and audio.get("codec_name") == "aac", "Invalid codecs")
    require(video.get("r_frame_rate") == "30/1", "Invalid frame rate")
    require(30 <= float(p["format"]["duration"]) <= 51, "Invalid final video duration")
    # Decode every frame to detect corruption.
    ffmpeg(["-xerror", "-i", path, "-f", "null", "-"])
    return p


def db_open(path):
    db = sqlite3.connect(path, timeout=10)
    db.execute("""CREATE TABLE IF NOT EXISTS jobs (
      id TEXT PRIMARY KEY, date TEXT NOT NULL, category TEXT NOT NULL, topic TEXT UNIQUE NOT NULL,
      digest TEXT NOT NULL, status TEXT NOT NULL, youtube_id TEXT, UNIQUE(date, category))""")
    return db


def digest(v):
    return hashlib.sha256(json.dumps(v, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def reserve(db, date, v):
    row = db.execute("SELECT digest,status FROM jobs WHERE id=?", (v["id"],)).fetchone()
    # Same ID must have identical content; no silently changing a rendered/uploaded video.
    if row:
        require(row[0] == digest(v), "ID already used with different content")
        return row[1]
    new = set(topic_key(v["topic"]).split())
    for (topic,) in db.execute("SELECT topic FROM jobs"):
        old = set(topic.split())
        require(not new or len(new & old) / len(new | old) < 0.8, "Similar topic already queued")
    try:
        db.execute("INSERT INTO jobs VALUES(?,?,?,?,?,'pending',NULL)",
                   (v["id"], date, v["category"], topic_key(v["topic"]), digest(v)))
        db.commit()
    except sqlite3.IntegrityError as e:
        raise ValueError("Duplicate topic or daily category") from e
    return "pending"


def mark(db, vid, status, youtube_id=None):
    db.execute("UPDATE jobs SET status=?,youtube_id=? WHERE id=?", (status, youtube_id, vid))
    db.commit()


def upload_body(manifest):
    require(manifest.get("demo") is False, "Demo must never upload")
    v = manifest["video"]
    validate_video(v)
    attributions = []
    require(len(manifest.get("credits", [])) == len(v["scenes"]), "Missing visual credits")
    for c in manifest["credits"]:
        require(c.get("license") in LICENSES, "Invalid manifest license")
        require(c.get("author") and c.get("source"), "Missing attribution")
        attributions.append(f'{c["author"]} | {c["license"]} {c["license_url"]} | {c["source"]} | {c["changes"]}')
    sources = "\n".join(s["url"] for s in v["sources"])
    description = v["description"] + "\n\nSources:\n" + sources + "\n\nVisual credits:\n" + "\n".join(dict.fromkeys(attributions))
    description += "\n\n" + " ".join(v["hashtags"])
    require(len(description.encode("utf-8")) <= 4900, "Description too long; shorten without removing credits")
    return {"snippet": {"title": v["title"], "description": description, "categoryId": "2"},
            "status": {"privacyStatus": "private", "selfDeclaredMadeForKids": v["made_for_kids"]}}


def youtube_client(secret_dir, expected_channel):
    require(re.fullmatch(r"UC[A-Za-z0-9_-]{22}", expected_channel or ""), "Configure expected YouTube channel ID")
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build
    secret_dir = Path(secret_dir)
    token = secret_dir / "token.json"
    creds = Credentials.from_authorized_user_file(str(token), SCOPES) if token.exists() else None
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
    elif not creds or not creds.valid:
        flow = InstalledAppFlow.from_client_secrets_file(str(secret_dir / "client_secrets.json"), SCOPES)
        creds = flow.run_local_server(port=0)
    secret_dir.mkdir(parents=True, exist_ok=True)
    token.write_text(creds.to_json(), encoding="utf-8")
    service = build("youtube", "v3", credentials=creds, cache_discovery=False)
    result = service.channels().list(part="id", mine=True).execute()
    require(expected_channel in [x["id"] for x in result.get("items", [])], "OAuth connected to wrong channel")
    return service


def private_upload(service, video_path, manifest):
    require(manifest.get("video_sha256") == file_sha(video_path), "Rendered file changed; do not upload")
    from googleapiclient.http import MediaFileUpload
    body = upload_body(manifest)
    request = service.videos().insert(part="snippet,status", body=body,
                                     media_body=MediaFileUpload(str(video_path), mimetype="video/mp4",
                                                                chunksize=8*1024*1024, resumable=True))
    response = None
    while response is None:
        _, response = request.next_chunk(num_retries=3)
    require(response.get("id") and response.get("status", {}).get("privacyStatus") == "private",
            "Upload response not confirmed private; inspect YouTube Studio")
    return response["id"]


def config():
    path = ROOT / "config.json"
    defaults = {"tts": "sapi" if os.name == "nt" else "flite", "wikimedia_user_agent": "",
                "youtube_channel_id": ""}
    if path.exists():
        defaults.update(read_json(path))
    return defaults


def process(batch_path, do_upload):
    date, videos = validate_batch(read_json(batch_path))
    cfg = config()
    data = ROOT / "data"
    data.mkdir(exist_ok=True)
    db = db_open(data / "jobs.sqlite")
    service = None
    failures = 0
    # Exclusive lock prevents two runners from reserving/uploading the same jobs.
    lock = data / "run.lock"
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        os.close(fd)
    except FileExistsError:
        raise ValueError("Another run is active (or stale run.lock; inspect before removing)")
    try:
        for v in videos:
            try:
                status = reserve(db, date, v)
                if status in ("uploaded", "uploading"):
                    print(f'{v["id"]}: {status}; skipping (inspect Studio if uploading)')
                    continue
                folder = data / "output" / v["id"]
                if status != "rendered":
                    require(cfg["wikimedia_user_agent"] or all(s["asset"]["type"] == "local" for s in v["scenes"]),
                            "Configure Wikimedia User-Agent with contact before downloading")
                    render(v, folder, ROOT / "assets", cfg["wikimedia_user_agent"], cfg["tts"])
                    mark(db, v["id"], "rendered")
                if do_upload:
                    manifest = read_json(folder / "manifest.json")
                    require(digest(manifest["video"]) == digest(v), "Manifest differs from queued script")
                    check_video(folder / "short.mp4")
                    upload_body(manifest)
                    require(manifest.get("video_sha256") == file_sha(folder / "short.mp4"), "Rendered file changed")
                    if service is None:
                        service = youtube_client(ROOT / "secrets", cfg["youtube_channel_id"])
                    mark(db, v["id"], "uploading")
                    youtube_id = private_upload(service, folder / "short.mp4", manifest)
                    mark(db, v["id"], "uploaded", youtube_id)
                    print(f'{v["id"]}: private upload {youtube_id}')
                else:
                    print(f'{v["id"]}: rendered (no upload)')
            except Exception as exc:
                # Do not automatically retry an ambiguous upload.
                print(f'{v["id"]}: FAILED: {type(exc).__name__}', file=sys.stderr)
                if isinstance(exc, (ValueError, FileNotFoundError)):
                    print(str(exc), file=sys.stderr)
                failures += 1
    finally:
        db.close()
        lock.unlink(missing_ok=True)
    return failures


def demo_video():
    root = ROOT / "data" / "demo-assets"
    root.mkdir(parents=True, exist_ok=True)
    narrations = [
        "Welcome to the TorqueLab production test. This is a demonstration of our automated video pipeline.",
        "Each scene uses a locally created image, an offline voice, and captions timed to the actual spoken words.",
        "The renderer assembles the scenes into a vertical video. It checks the resolution and audio before marking the file ready.",
        "This is only a test, not automotive news. Nothing is sent to YouTube. Review the graphics, readability, and narration before creating real episodes.",
        "Once the system passes your review, add verified research and licensed automotive images to produce the first real TorqueLab short."
    ]
    scenes = []
    for i, narration in enumerate(narrations):
        name = f"test-{i}.png"
        # Original abstract test card, not a third-party photo.
        ffmpeg(["-f", "lavfi", "-i", f"color=c=0x{['b52f26','335c81','23695f','862f4b','9e5927'][i]}:s=900x900",
                "-vf", f"drawbox=x=100:y={120+i*55}:w=700:h=120:color=white@0.8:t=fill,"
                       "drawbox=x=100:y=600:w=700:h=70:color=black@0.4:t=fill",
                "-frames:v", "1", "-threads", "1", root / name])
        scenes.append({"narration": narration, "visual_reviewed": True, "asset":
                       {"type": "local", "path": name, "license": "Owned", "author": "TorqueLab test graphics"}})
    v = {"id": "demo-pipeline", "category": "engineering", "topic": "Pipeline test",
         "title": "TorqueLab pipeline test (do not upload)", "description": "Local test only",
         "hashtags": [], "made_for_kids": False, "scenes": scenes}
    return render(v, ROOT / "data" / "demo", root, "", config()["tts"], demo=True)


def sync_queue(date):
    # Fetch data only; never checkout or execute remote scripts. Git handles auth locally.
    require((ROOT / ".git").exists(), "Queue sync requires a Git clone")
    path = ROOT / "inbox" / f"{date}.json"
    if path.exists():
        return path
    run(["git", "fetch", "--no-tags", "origin", "main"], ROOT)
    p = subprocess.run(["git", "show", f"FETCH_HEAD:queue/{date}.json"], cwd=ROOT,
                       capture_output=True, timeout=30)
    if p.returncode:
        return path
    require(len(p.stdout) <= 1_000_000, "Queue batch exceeds limit")
    batch = json.loads(p.stdout)
    batch_date, _ = validate_batch(batch)
    require(batch_date == date, "Queue date mismatch")
    path.parent.mkdir(exist_ok=True)
    write_json(path, batch)
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("demo", help="Render original test graphics and real offline narration; never upload")
    sub.add_parser("doctor", help="Verify tools and show TTS engine")
    sub.add_parser("authorize", help="Connect OAuth locally and confirm expected channel")
    sub.add_parser("status", help="Show local job history")
    batch = sub.add_parser("run")
    batch.add_argument("--batch", type=Path)
    batch.add_argument("--upload-private", action="store_true")
    batch.add_argument("--sync-queue", action="store_true", help="Opt-in GitHub queue data fetch")
    val = sub.add_parser("validate")
    val.add_argument("batch", type=Path)
    args = parser.parse_args()
    if args.cmd == "doctor":
        for tool in ("ffmpeg", "ffprobe"):
            require(shutil.which(tool), f"Install {tool}")
        filters = subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True, check=True).stdout
        for name in ("ass", "drawtext"):
            require(re.search(r"\b" + name + r"\b", filters), f"FFmpeg missing {name}")
        if config()["tts"] == "flite":
            require(re.search(r"\bflite\b", filters), "FFmpeg missing flite")
        print("TTS engine:", config()["tts"])
        print("IST date:", today())
    elif args.cmd == "demo":
        print(demo_video())
    elif args.cmd == "authorize":
        youtube_client(ROOT / "secrets", config()["youtube_channel_id"])
        print("Correct YouTube channel authorized")
    elif args.cmd == "validate":
        date, videos = validate_batch(read_json(args.batch))
        print(f"{date}: {len(videos)} structurally valid videos")
    elif args.cmd == "status":
        (ROOT / "data").mkdir(exist_ok=True)
        with db_open(ROOT / "data" / "jobs.sqlite") as db:
            for row in db.execute("SELECT id,date,category,status,youtube_id FROM jobs ORDER BY date,id"):
                print(*row, sep=" | ")
    else:
        require(not (args.batch and args.sync_queue), "Choose explicit batch or sync queue")
        path = sync_queue(today()) if args.sync_queue else args.batch or ROOT / "inbox" / f"{today()}.json"
        if not path.exists():
            print(f"No daily batch: {path}. Nothing produced or uploaded.", file=sys.stderr)
            return 2
        return int(bool(process(path, args.upload_private)))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, FileNotFoundError, subprocess.SubprocessError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
