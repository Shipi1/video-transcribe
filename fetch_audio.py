"""Fetch chosen YouTube videos as transcription-ready audio."""

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, urlsplit


def video_id(value):
    url = urlsplit(value if "://" in value else "https://" + value)
    parts = url.path.strip("/").split("/")
    key = ""
    if url.hostname == "youtu.be" and len(parts) == 1:
        key = parts[0]
    elif url.hostname in {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"}:
        if parts == ["watch"]:
            key = parse_qs(url.query).get("v", [""])[0]
        elif len(parts) == 2 and parts[0] in {"shorts", "live", "embed"}:
            key = parts[1]
    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", key):
        raise ValueError(f"Expected an individual YouTube video URL: {value}")
    return key


def fetch(url, folder, auth_options=()):
    key = video_id(url)
    output = folder / f"{key}.flac"
    metadata = output.with_suffix(".info.json")
    have_audio = output.is_file() and output.stat().st_size > 0
    if have_audio and metadata.is_file():
        print(f"Already fetched {output}")
        return
    with TemporaryDirectory(dir=folder) as stage:
        subprocess.run([
            sys.executable, "-m", "yt_dlp", "--ignore-config", "--no-playlist",
            *auth_options, "--js-runtimes", "node", "--abort-on-unavailable-fragments",
            "--write-info-json", "-o", "media.%(ext)s", "-o", "infojson:video.%(ext)s",
            *(["--skip-download"] if have_audio else ["-f", "bestaudio"]),
            "--", f"https://www.youtube.com/watch?v={key}"
        ], cwd=stage, check=True)
        raw = Path(stage) / "video.info.json"
        info = json.loads(raw.read_text(encoding="utf-8"))
        if info.get("id") != key:
            raise ValueError(f"Unexpected video ID in metadata for {key}")
        fields = ("id", "title", "uploader", "channel", "upload_date", "release_date",
                  "tags", "categories")
        compact = {field: info[field] for field in fields if info.get(field)}
        raw.write_text(json.dumps(compact, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if have_audio:
            os.replace(raw, metadata)
            print(f"Saved metadata for {output}")
            return
        source, = Path(stage).glob("media.*")
        ready = Path(stage) / "ready.flac"
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-i", str(source),
                        "-map", "0:a:0", "-ac", "1", "-ar", "16000", "-sample_fmt", "s16",
                        "-c:a", "flac", str(ready)], check=True)
        os.replace(raw, metadata)
        os.replace(ready, output)
    print(f"Saved {output}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("urls", nargs="*", help="One or more YouTube video URLs")
    parser.add_argument("--list", type=Path, help="UTF-8 text file containing one URL per line")
    parser.add_argument("--audio-dir", type=Path, default=Path("audio_sources"))
    auth = parser.add_mutually_exclusive_group()
    auth.add_argument("--cookies", type=Path, metavar="FILE", help="Use a Netscape-format cookies file")
    auth.add_argument("--cookies-from-browser", metavar="BROWSER", help="Use a local browser profile, e.g. firefox")
    args = parser.parse_args()
    auth_options = []
    if args.cookies:
        cookie_file = args.cookies.expanduser().resolve()
        if not cookie_file.is_file():
            parser.error(f"Cookie file does not exist: {cookie_file}")
        auth_options = ["--cookies", str(cookie_file)]
    elif args.cookies_from_browser:
        auth_options = ["--cookies-from-browser", args.cookies_from_browser]
    urls = args.urls
    if args.list:
        lines = args.list.read_text(encoding="utf-8-sig").splitlines()
        urls.extend(line.strip() for line in lines if line.strip() and not line.lstrip().startswith("#"))
    if not urls:
        parser.error("Provide YouTube URLs or a nonempty --list file.")
    args.audio_dir.mkdir(parents=True, exist_ok=True)
    failed = False
    for url in urls:
        try:
            fetch(url, args.audio_dir, auth_options)
        except (ValueError, OSError, subprocess.CalledProcessError) as exc:
            print(f"Fetch failed for {url}: {exc}", file=sys.stderr)
            failed = True
    return int(failed)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except (OSError, UnicodeError) as exc:
        sys.exit(str(exc))
