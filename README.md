# Audio to Markdown

Turn a downloaded YouTube audio file (Opus in Ogg or WebM, for example) into a UTF-8 Markdown transcript. The command processes the recording in its original language and writes one timestamped bullet per recognized segment. Each time is measured from the start of the audio.

## Setup and use

Use Python 3.11, FFmpeg (including ffprobe), and a supported JavaScript runtime for YouTube, such as Deno or Node.js 22 or newer. Run these commands from this directory on Linux or macOS.

```sh
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

## Phase 1 — fetch the audio

Put one video URL per line in `videos.txt`, then run the fetch command. Blank lines and lines beginning with `#` are ignored.

```sh
.venv/bin/python fetch_audio.py --list videos.txt
```

You can also pass one or more quoted URLs directly. The downloader requests the best available audio-only stream and converts it to 16 kHz mono FLAC. Each finished recording appears in `audio_sources/<youtube-id>.flac`. Repeated links reuse the same file. If a download fails, the command continues with the other links and returns a failure status so you can retry the list.

If YouTube requests sign-in on the VPS, export your own YouTube session cookies in Netscape format and transfer the file privately to the VPS. Restrict access with `chmod 600 ~/youtube-cookies.txt`, then run:

```sh
.venv/bin/python fetch_audio.py --cookies ~/youtube-cookies.txt --list videos.txt
```

On a machine with a signed-in local Firefox profile, you can use `--cookies-from-browser firefox`. Both options also work with individual video URLs. [yt-dlp's YouTube cookie export instructions](https://github.com/yt-dlp/yt-dlp/wiki/Extractors#exporting-youtube-cookies)

## Phase 2 — transcribe the folder

```sh
.venv/bin/python transcribe_folder.py
```

This scans the files directly inside `audio_sources/`, including existing Opus, WebM, MP3, and WAV files. Each transcript goes to `transcripts/<audio-filename>.md`. Reruns skip existing transcripts. Use `--force` after replacing an audio source or to regenerate transcripts with another model. Use the same `--audio-dir` for both commands to change the handoff folder, and `--output-dir` to change the batch transcript destination.

The first run downloads the multilingual `small` model. Subsequent runs reuse the cached model. Audio processing runs locally on the CPU. The decoder bundled with the Python dependency reads the audio directly.

For a single recording, run `.venv/bin/python transcribe.py "interview.opus"`. This writes `interview.md` beside the recording. Use `-o` to choose another destination, `--language es` to specify Spanish, or `--model large-v3` to use a larger model with higher CPU and memory requirements. You can also pass a downloaded faster-whisper model directory to `--model`. Use `--force` to replace an existing transcript once transcription succeeds.

## Transcript metadata

Phase 1 saves video details in `<youtube-id>.info.json` beside the audio. Phase 2 includes the available title, uploader or channel, video URL, release date, upload date, source tags, and categories. A separate section lists up to eight subject phrases extracted locally from the spoken text using YAKE. This also works for imported audio without YouTube metadata. For audio downloaded outside this tool, place its matching yt-dlp `.info.json` alongside it (for example, `interview.info.json` for `interview.opus`).

To upgrade an existing collection, install the updated requirements, rerun phase 1 with the original URLs to fetch missing metadata, and run phase 2 with `--force` to regenerate existing transcripts.

## Example output

```markdown
# Audio transcript

- Video title: How we conduct follow-up interviews
- Uploaded by: Interview Workshop
- Upload date: 2024-05-18
- Source tags: interviewing, research methods
- Source file: interview.opus
- Language: en
- Audio duration: 00:00:08.400

## Transcript

- [00:00:00.520 → 00:00:04.100] What changed after the first interview?
- [00:00:04.320 → 00:00:08.160] We started asking people to describe a specific day.
```

Timestamps cover recognized speech, so gaps are expected. Check names, numbers, and unclear passages against the recording when accuracy matters.
