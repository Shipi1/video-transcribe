"""Fetch and transcribe a video list with resumable output on Google Drive."""

import argparse
from types import SimpleNamespace
from pathlib import Path
import subprocess
import sys

from fetch_audio import fetch, video_id
from transcribe import load_model, transcribe


class ColabModel:
    """Limit decoded audio held in RAM for long fetcher-produced FLACs."""

    def __init__(self, model):
        self.model = model

    def transcribe(self, path, **options):
        import soundfile as sf

        info = sf.info(path)
        block = 300 * info.samplerate
        if info.frames <= 3 * block:
            return self.model.transcribe(path, **options)
        if info.samplerate != 16000 or info.channels != 1:
            raise ValueError("Expected the fetcher's 16 kHz mono audio")

        samples, _ = sf.read(path, frames=block, dtype="float32")
        first, detected = self.model.transcribe(samples, **options)
        options["language"] = detected.language

        def segments():
            print(f"Transcribing minute 0 of {info.duration / 60:.1f}", flush=True)
            yield from first
            with sf.SoundFile(path) as stream:
                stream.seek(block)
                while stream.tell() < info.frames:
                    start = stream.tell() / info.samplerate
                    print(f"Transcribing minute {start / 60:.0f} of {info.duration / 60:.1f}", flush=True)
                    samples = stream.read(block, dtype="float32")
                    parts, _ = self.model.transcribe(samples, **options)
                    for part in parts:
                        yield SimpleNamespace(start=start + part.start, end=start + part.end, text=part.text)

        return segments(), SimpleNamespace(language=detected.language, duration=info.duration)


def run(folder, url_list=None):
    audio_dir = folder / "audio_sources"
    output_dir = folder / "transcripts"
    urls = (url_list or folder / "videos.txt").read_text(encoding="utf-8-sig").splitlines()
    urls = list(dict.fromkeys(line.strip() for line in urls if line.strip() and not line.lstrip().startswith("#")))
    if not urls:
        raise ValueError("videos.txt contains no URLs")
    audio_dir.mkdir(exist_ok=True)
    output_dir.mkdir(exist_ok=True)
    model = None
    failed = []
    for index, url in enumerate(urls, start=1):
        print(f"[{index}/{len(urls)}] {url}", flush=True)
        try:
            source = audio_dir / (video_id(url) + ".flac")
            output = output_dir / (source.name + ".md")
            if output.is_file() and output.stat().st_size:
                print(f"Already transcribed {source.name}")
                continue
            fetch(url, audio_dir)
        except (ValueError, OSError, subprocess.CalledProcessError) as exc:
            print(f"Fetch failed for {url}: {exc}", file=sys.stderr)
            failed.append(url)
            continue
        if model is None:
            model = ColabModel(load_model("small", "cuda"))
        try:
            # Drive supports rename for publishing the completed temporary file.
            transcribe(source, output, model, language=None, force=True)
        except (ValueError, OSError, RuntimeError) as exc:
            print(f"Transcription failed for {url}: {exc}", file=sys.stderr)
            failed.append(url)
    if failed:
        print("Retry these URLs by rerunning the batch:", *failed, sep="\n", file=sys.stderr)
    return int(bool(failed))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="Folder containing videos.txt")
    parser.add_argument("--list", type=Path, help="Read URLs from this file")
    args = parser.parse_args()
    sys.exit(run(args.folder, args.list))
