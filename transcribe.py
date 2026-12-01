"""Transcribe a local audio file to timestamped Markdown."""

import argparse
from datetime import datetime
import json
import re
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile


def timestamp(seconds):
    minutes, millis = divmod(round(seconds * 1000), 60_000)
    hours, minutes = divmod(minutes, 60)
    seconds, millis = divmod(millis, 1000)
    return f"{hours:02}:{minutes:02}:{seconds:02}.{millis:03}"


def load_model(name, device="cpu"):
    try:
        from faster_whisper import WhisperModel
    except ModuleNotFoundError as exc:
        raise RuntimeError("Install the dependencies with python -m pip install -r requirements.txt") from exc

    print(f"Loading {name} on {device}…", file=sys.stderr)
    return WhisperModel(name, device=device, compute_type="float16" if device == "cuda" else "int8")


def video_header(source):
    sidecar = source.with_suffix(".info.json")
    if not sidecar.is_file():
        return ""
    try:
        data = json.loads(sidecar.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("expected a JSON object")
    except (OSError, ValueError) as exc:
        print(f"Skipping metadata from {sidecar}: {exc}", file=sys.stderr)
        return ""

    fields = {"Video title": data.get("title"), "Uploaded by": data.get("uploader") or data.get("channel")}
    for label, key in (("Release date", "release_date"), ("Upload date", "upload_date")):
        value = data.get(key)
        if isinstance(value, str) and re.fullmatch(r"[0-9]{8}", value):
            try:
                fields[label] = datetime.strptime(value, "%Y%m%d").date().isoformat()
            except ValueError:
                pass
    key = data.get("id")
    if isinstance(key, str) and re.fullmatch(r"[A-Za-z0-9_-]{11}", key):
        fields["Video URL"] = f"https://www.youtube.com/watch?v={key}"
    for label, key in (("Source tags", "tags"), ("Categories", "categories")):
        values = data.get(key)
        if isinstance(values, list):
            fields[label] = ", ".join(dict.fromkeys(v.strip() for v in values if isinstance(v, str) and v.strip()))
    return "".join(f"- {label}: {' '.join(value.split())}\n" for label, value in fields.items()
                   if isinstance(value, str) and value.strip())


def subject_tags(text, language):
    try:
        import yake
        extractor = yake.KeywordExtractor(lan=language, n=3, top=8)
        return [phrase for phrase, score in extractor.extract_keywords(text)]
    except Exception as exc:
        print(f"Could not extract transcript keywords: {exc}", file=sys.stderr)
        return []


def transcribe(source, output, model, language, force):
    if output.resolve() == source.resolve() or (output.exists() and output.samefile(source)):
        raise ValueError("The output path refers to the input audio file.")
    if output.exists() and not force:
        raise ValueError(f"{output} already exists. Choose another output or use --force.")
    if not output.parent.is_dir():
        raise ValueError(f"Output directory does not exist: {output.parent}")

    segments, info = model.transcribe(str(source), language=language,
                                      task="transcribe", beam_size=5, vad_filter=True)
    temp_path = None
    try:
        with NamedTemporaryFile(mode="w", dir=output.parent, suffix=".tmp",
                                encoding="utf-8", delete=False) as doc:
            temp_path = Path(doc.name)
            doc.write("# Audio transcript\n\n")
            doc.write(video_header(source))
            doc.write(f"- Source file: {' '.join(source.name.splitlines())}\n")
            doc.write(f"- Language: {info.language}\n")
            doc.write(f"- Audio duration: {timestamp(info.duration)}\n\n")
            doc.write("## Transcript\n\n")
            spoken = []
            for segment in segments:
                words = " ".join(segment.text.split())
                if words:
                    doc.write(f"- [{timestamp(segment.start)} → {timestamp(segment.end)}] {words}\n")
                    spoken.append(words)
            if spoken:
                tags = subject_tags(" ".join(spoken), info.language)
                if tags:
                    doc.write("\n## Subject tags from the transcript\n\n")
                    for tag in tags:
                        doc.write(f"- {tag}\n")
            else:
                doc.write("*No speech detected.*\n")

        if force:
            os.replace(temp_path, output)
        else:
            # Publish atomically even if another transcription finishes first.
            os.link(temp_path, output)
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)
    print(f"Wrote {len(spoken)} segments to {output}")


def add_model_options(parser):
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    parser.add_argument("--language", help="Spoken language code such as en or es (default: detect)")
    parser.add_argument("--model", default="small", help="Whisper model name or local model directory (default: small)")
    parser.add_argument("--force", action="store_true", help="Replace an existing transcript after success")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audio", type=Path, help="Local audio file, e.g. a YouTube .opus download")
    parser.add_argument("-o", "--output", type=Path, help="Markdown destination (default: beside the audio)")
    add_model_options(parser)
    args = parser.parse_args()
    try:
        if not args.audio.is_file():
            raise ValueError(f"Audio file does not exist: {args.audio}")
        output = args.output or args.audio.with_suffix(".md")
        transcribe(args.audio, output, load_model(args.model, args.device), args.language, args.force)
    except KeyboardInterrupt:
        parser.exit(130, "Transcription interrupted.\n")
    except Exception as exc:
        parser.exit(1, f"Transcription failed: {exc}\n")


if __name__ == "__main__":
    main()
