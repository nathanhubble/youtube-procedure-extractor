# youtube-procedure-extractor

A CLI tool that takes a YouTube tutorial URL and emits a clean, structured Markdown procedure document via Gemini's native multimodal video analysis. No video downloads, no transcription pipeline - Gemini ingests the YouTube URL directly.

## What it does

Runs three sequential analysis phases on each video and compiles the outputs into a single Markdown procedure doc:

1. **Overview** - title, length, summary, prerequisites, main sections, key outcomes
2. **Step-by-step instructions** - numbered steps with timestamps, actions, settings, visual references
3. **Technical details** - tool names, settings, file paths, keyboard shortcuts, plugins, URLs, code

The output is a reusable reference doc you can keep instead of re-watching the video.

## Why it exists

"Watch and take notes" is slow. This runs three targeted prompts over the video and writes a structured reference doc in roughly 60-90 seconds per video. I built it because I was burning hours each week extracting steps from AI tutorials by hand.

## Stack

- Python 3.9+
- `google-genai` SDK (Gemini's native video analysis)
- `python-dotenv` (optional, for `.env` loading)

## Setup

```bash
pip install -r requirements.txt
cp .env.example .env
# Edit .env and add your Gemini API key
```

Get a Gemini API key at [aistudio.google.com](https://aistudio.google.com).

## Usage

Single video:

```bash
python extract.py https://youtu.be/dQw4w9WgXcQ --output-dir ./procedures
```

Batch mode:

```bash
python extract.py --batch \
  https://youtu.be/url1 \
  https://youtu.be/url2 \
  --output-dir ./procedures
```

Use a different model (default is `gemini-2.5-flash`):

```bash
python extract.py https://youtu.be/dQw4w9WgXcQ --model gemini-2.5-pro
```

Save raw JSON responses alongside the markdown:

```bash
python extract.py https://youtu.be/dQw4w9WgXcQ --json-dir ./raw
```

Output files are named `<slug>--<video-id>.md` so they're unique even when titles collide.

## Key technical features

- **3-phase prompt decomposition** - separating overview, steps, and technical details produces cleaner output than one mega-prompt
- **Native YouTube ingestion** - no `yt-dlp`, no transcript extraction step, no downloaded video files
- **Exponential backoff** on rate-limit errors (`429` / `RESOURCE_EXHAUSTED`)
- **Batch mode** with cooldown delays between videos to avoid hitting quotas
- **Filename sanitization** with multiple regex fallback patterns for title extraction
- **Single-file CLI** - no framework, no config wizard, just `python extract.py <url>`

## Scope and limitations

- Quality depends on Gemini's video understanding - generally strong on screen-recorded tutorials, weaker on whiteboard / physical demo content
- Rate-limited by your Gemini API quota
- Markdown output only - no PDF / HTML export
- No semantic search / query layer over the extracted procedures (one-shot extraction tool)
- Not included: batch URL discovery, LLM-based "verify the extracted steps" pass, multi-language output

## License

MIT
