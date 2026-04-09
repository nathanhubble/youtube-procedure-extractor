#!/usr/bin/env python3
"""
youtube-procedure-extractor: Extract step-by-step procedures from YouTube tutorials via Gemini.

Uses Gemini's native YouTube video analysis to extract structured procedures
from tutorial videos. Runs 3 analysis phases per video:
  1. Overview (title, summary, prerequisites, sections)
  2. Step-by-step instructions (actions, timestamps, visual refs)
  3. Technical details (code, commands, configs)

Usage:
  python3 extract.py <youtube_url> [--output-dir path] [--model gemini-2.5-flash]
  python3 extract.py --batch url1 url2 url3 [--output-dir path]

Requires: GEMINI_API_KEY in environment or .env file.
"""

import os
import sys
import json
import re
import argparse
import time
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from google import genai


def get_client():
    """Initialize Gemini client."""
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        print("ERROR: GEMINI_API_KEY not found in environment or .env")
        sys.exit(1)
    return genai.Client(api_key=api_key)


def sanitize_filename(title: str) -> str:
    """Convert a video title to a safe filename slug."""
    slug = title.lower().strip()
    slug = re.sub(r"[^a-z0-9\s-]", "", slug)
    slug = re.sub(r"[\s]+", "-", slug)
    slug = re.sub(r"-+", "-", slug)
    return slug[:80].strip("-")


def extract_video_id(url: str) -> str:
    """Extract YouTube video ID from various URL formats."""
    patterns = [
        r"(?:v=|\/v\/|youtu\.be\/)([a-zA-Z0-9_-]{11})",
        r"^([a-zA-Z0-9_-]{11})$",
    ]
    for pattern in patterns:
        match = re.search(pattern, url)
        if match:
            return match.group(1)
    return url


def call_gemini(client, model: str, prompt: str, video_url: str, retries: int = 3) -> str:
    """Send a prompt + YouTube video to Gemini and return the response text."""
    for attempt in range(retries):
        try:
            response = client.models.generate_content(
                model=model,
                contents=[
                    genai.types.Content(
                        parts=[
                            genai.types.Part(text=prompt),
                            genai.types.Part(
                                file_data=genai.types.FileData(
                                    file_uri=video_url,
                                    mime_type="video/*",
                                )
                            ),
                        ]
                    )
                ],
            )
            return response.text
        except Exception as e:
            err = str(e)
            if "429" in err or "RESOURCE_EXHAUSTED" in err:
                wait = 2 ** (attempt + 1)
                print(f"  Rate limited, waiting {wait}s...")
                time.sleep(wait)
                continue
            if attempt < retries - 1:
                print(f"  Attempt {attempt + 1} failed: {err}, retrying...")
                time.sleep(2)
                continue
            raise


# --- Prompt Templates ---

OVERVIEW_PROMPT = """Analyze this YouTube video and provide a structured breakdown.

Provide:
1. VIDEO TITLE - the exact title
2. APPROXIMATE LENGTH - in minutes
3. SUMMARY - what the video teaches in 2-3 sentences
4. PREREQUISITES - what tools, software, accounts, or knowledge is needed before starting
5. MAIN SECTIONS - list the major sections/chapters with approximate timestamps (MM:SS)
6. KEY OUTCOMES - what the viewer can do after watching this video

Be specific and concrete. Don't say "the presenter shows techniques" - say what the techniques are.
Format as clean markdown with headers."""

STEPS_PROMPT = """Extract detailed step-by-step instructions from this video tutorial.

For each major step in the video:
1. STEP NUMBER and TITLE
2. TIMESTAMP - approximately when this step occurs (MM:SS)
3. ACTION - what to do, in imperative form ("Click File > New", "Set the value to 0.5")
4. DETAILS - any specific values, settings, parameters, menu paths shown
5. VISUAL REFERENCE - describe what the screen/result should look like after this step
6. COMMON MISTAKES - if the presenter mentions pitfalls or warnings, note them

Format as a numbered markdown list with sub-bullets. Be extremely specific about values, menu paths, UI elements, and settings.
If the presenter says "adjust to taste" or similar, note the value they actually used in the demo.
If the presenter demonstrates something visually on screen, describe what they're doing in detail."""

TECHNICAL_PROMPT = """Extract all technical details, configurations, and specific settings from this video.

Extract:
1. All TOOL/SOFTWARE NAMES and versions mentioned
2. All SPECIFIC SETTINGS or configuration values shown or mentioned
3. All FILE NAMES, paths, or project structures referenced
4. All KEYBOARD SHORTCUTS or hotkeys demonstrated
5. All PLUGINS, EXTENSIONS, or add-ons used
6. All URLS, links, or resources mentioned
7. Any CODE or formulas shown on screen (reconstruct what's visible)
8. Any DEPENDENCIES or prerequisites installed during the video
9. Workflow/process names or template names referenced

For each item: provide the exact value/name, not a description.
Format as clean markdown with categorized sections."""


def analyze_video(client, model: str, video_url: str, verbose: bool = True) -> dict:
    """Run all 3 analysis phases on a single video."""
    canonical_url = video_url
    video_id = extract_video_id(video_url)
    if not video_url.startswith("http"):
        canonical_url = f"https://www.youtube.com/watch?v={video_id}"

    results = {}

    phases = [
        ("overview", OVERVIEW_PROMPT),
        ("steps", STEPS_PROMPT),
        ("technical", TECHNICAL_PROMPT),
    ]

    for phase_name, prompt in phases:
        if verbose:
            print(f"  Phase: {phase_name}...")
        text = call_gemini(client, model, prompt, canonical_url)
        results[phase_name] = text
        # Small delay between phases to avoid rate limits
        time.sleep(1)

    return {
        "video_url": canonical_url,
        "video_id": video_id,
        "phases": results,
    }


def extract_title_from_overview(overview: str, video_id: str) -> str:
    """Extract the actual video title from Gemini's overview response."""
    patterns = [
        r"(?:VIDEO TITLE|Title)[\s:\-]+\*{0,2}(.+?)\*{0,2}\s*$",
        r"^#+\s+(?:\d+\.\s+)?(?:VIDEO TITLE[\s:\-]+)?(.+?)(?:\s*-\s*Extracted)?$",
        r"\*\*(?:Video Title|Title)\*\*[\s:\-]+(.+?)$",
    ]
    for pattern in patterns:
        match = re.search(pattern, overview, re.IGNORECASE | re.MULTILINE)
        if match:
            title = match.group(1).strip().strip("*#- ")
            if title.lower() not in ("video title", "youtube video analysis", "1", "1."):
                return title
    return f"Video {video_id}"


def compile_procedure_doc(analysis: dict, date: str) -> tuple:
    """Compile Gemini analysis phases into a single procedure document."""
    overview = analysis["phases"]["overview"]
    steps = analysis["phases"]["steps"]
    technical = analysis["phases"]["technical"]
    url = analysis["video_url"]

    title = extract_title_from_overview(overview, analysis["video_id"])

    doc = f"""# {title} - Extracted Procedure

**Source**: {url}
**Extracted**: {date}

---

## Overview

{overview}

---

## Step-by-Step Instructions

{steps}

---

## Technical Details & Configuration

{technical}

---

## Notes

- This procedure was extracted via Gemini video analysis. Some visual-only steps may have reduced fidelity.
- If a step seems unclear, watch the source video at the referenced timestamp.
- Extracted on {date} using Gemini video analysis.
"""
    return doc, title


def main():
    parser = argparse.ArgumentParser(description="Extract procedures from YouTube tutorials via Gemini")
    parser.add_argument("urls", nargs="*", help="YouTube URLs to analyze")
    parser.add_argument("--batch", nargs="*", help="Batch mode: multiple URLs")
    parser.add_argument("--output-dir", default="./output", help="Output directory for procedure docs")
    parser.add_argument("--model", default="gemini-2.5-flash", help="Gemini model to use (gemini-2.5-pro for higher quality)")
    parser.add_argument("--json-dir", default=None, help="Also save raw JSON responses")
    args = parser.parse_args()

    urls = args.urls or args.batch or []
    if not urls:
        print("ERROR: Provide at least one YouTube URL")
        sys.exit(1)

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    json_dir = Path(args.json_dir) if args.json_dir else None
    if json_dir:
        json_dir.mkdir(parents=True, exist_ok=True)

    client = get_client()
    date = time.strftime("%Y-%m-%d")

    print(f"Analyzing {len(urls)} video(s) with {args.model}...")
    print(f"Output: {output_dir}\n")

    results = []
    for i, url in enumerate(urls, 1):
        print(f"[{i}/{len(urls)}] {url}")
        try:
            analysis = analyze_video(client, args.model, url)
            doc, title = compile_procedure_doc(analysis, date)

            slug = sanitize_filename(title)
            vid_id = extract_video_id(url)
            doc_path = output_dir / f"{slug}--{vid_id}.md"
            doc_path.write_text(doc)
            print(f"  -> {doc_path}")

            if json_dir:
                json_path = json_dir / f"{slug}--{vid_id}.json"
                json_path.write_text(json.dumps(analysis, indent=2))

            results.append({"url": url, "title": title, "file": str(doc_path), "status": "ok"})
        except Exception as e:
            print(f"  ERROR: {e}")
            results.append({"url": url, "title": "unknown", "file": None, "status": f"error: {e}"})

        if i < len(urls):
            print("  Cooling down 3s...")
            time.sleep(3)

    ok = sum(1 for r in results if r["status"] == "ok")
    print(f"\nDone: {ok}/{len(results)} videos extracted successfully.")
    for r in results:
        status = "OK" if r["status"] == "ok" else r["status"]
        print(f"  {status}: {r['url']} -> {r.get('file', 'N/A')}")

    return results


if __name__ == "__main__":
    main()
