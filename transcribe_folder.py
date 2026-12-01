"""Transcribe every audio file in the sources folder to timestamped Markdown."""

import argparse
from pathlib import Path
import sys

from transcribe import add_model_options, load_model, transcribe


AUDIO_EXTENSIONS = {".aac", ".aif", ".aiff", ".alac", ".flac", ".m4a", ".mp3", ".mp4",
                    ".oga", ".ogg", ".opus", ".wav", ".webm", ".wma"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audio-dir", type=Path, default=Path("audio_sources"))
    parser.add_argument("--output-dir", type=Path, default=Path("transcripts"))
    add_model_options(parser)
    args = parser.parse_args()
    if not args.audio_dir.is_dir():
        parser.error(f"Missing audio folder: {args.audio_dir}. Run fetch_audio.py first.")
    sources = sorted(p for p in args.audio_dir.iterdir()
                     if p.is_file() and p.suffix.lower() in AUDIO_EXTENSIONS)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    model = None
    failed = False
    for source in sources:
        output = args.output_dir / (source.name + ".md")
        if output.is_file() and not args.force:
            print(f"Already transcribed {source.name}")
            continue
        if model is None:
            model = load_model(args.model, args.device)
        try:
            transcribe(source, output, model, args.language, args.force)
        except Exception as exc:
            print(f"Failed to transcribe {source.name}: {exc}", file=sys.stderr)
            failed = True
    if not sources:
        print(f"No audio files in {args.audio_dir}")
    return int(failed)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except Exception as exc:
        sys.exit(f"Transcription failed: {exc}")
