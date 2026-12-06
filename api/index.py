
import os
import re
import secrets
import logging

from urllib.parse import urlparse, parse_qs
from fastapi import FastAPI, HTTPException, Header
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel

from youtube_transcript_api import YouTubeTranscriptApi
from youtube_transcript_api._errors import (
    NoTranscriptFound,
    TranscriptsDisabled,
    VideoUnavailable,
    RequestBlocked,
    IpBlocked
)

# Logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("yt-transcript-api")

# FastAPI Application
app = FastAPI(
    title="YT Transcript API",
    description="Extract YouTube video and Shorts transcripts",
    version="1.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json"
)


# Request Model
class TranscriptRequest(BaseModel):
    url: str
    language: str = "hi"
    format: str = "json"


# Extract YouTube Video ID
def video_id(value):
    value = value.strip()

    if re.fullmatch(r"[A-Za-z0-9_-]{11}", value):
        return value

    if not value.startswith(("http://", "https://")):
        value = "https://" + value

    parsed = urlparse(value)
    host = parsed.hostname
    vid = ""

    if host == "youtu.be":
        vid = parsed.path.strip("/").split("/")[0]

    elif host in (
        "youtube.com",
        "www.youtube.com",
        "m.youtube.com",
        "music.youtube.com"
    ):
        if parsed.path == "/watch":
            vid = parse_qs(parsed.query).get("v", [""])[0]

        else:
            parts = parsed.path.strip("/").split("/")

            if len(parts) >= 2 and parts[0] in (
                "shorts",
                "live",
                "embed",
                "v"
            ):
                vid = parts[1]

    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", vid):
        raise HTTPException(
            status_code=400,
            detail="Invalid YouTube URL or Video ID"
        )

    return vid


# Timestamp Formatter
def stamp(t, separator):
    milliseconds = max(0, round(t * 1000))

    seconds, milliseconds = divmod(milliseconds, 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)

    return (
        f"{hours:02}:{minutes:02}:{seconds:02}"
        f"{separator}{milliseconds:03}"
    )


# API Key Authentication
def verify_api_key(provided_key):
    server_key = os.getenv("TRANSCRIPT_API_KEY")

    if not server_key:
        raise HTTPException(
            status_code=503,
            detail="Server API key not configured"
        )

    if not secrets.compare_digest(
        provided_key.encode(),
        server_key.encode()
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid API key"
        )


# Health Check
@app.get("/health")
@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "service": "YT Transcript API",
        "version": "1.1.0",
        "api_key_configured": bool(
            os.getenv("TRANSCRIPT_API_KEY")
        )
    }


# Transcript Extraction
@app.post("/v1/transcript")
@app.post("/api/v1/transcript")
def transcript(
    req: TranscriptRequest,
    x_api_key: str = Header(default="")
):

    # Verify API Key
    verify_api_key(x_api_key)

    # Extract Video ID
    vid = video_id(req.url)

    output_format = req.format.strip().lower()
    language = req.language.strip().lower()

    # Validate Output Format
    if output_format not in ("json", "txt", "srt", "vtt"):
        raise HTTPException(
            status_code=400,
            detail="Unsupported output format"
        )

    if not language:
        raise HTTPException(
            status_code=400,
            detail="Language code is required"
        )

    # Fetch YouTube Transcript
    try:
        youtube = YouTubeTranscriptApi()

        if language == "auto":
            available = list(youtube.list(vid))

            if not available:
                raise HTTPException(
                    status_code=404,
                    detail="No captions available"
                )

            result = available[0].fetch()

        else:
            result = youtube.fetch(
                vid,
                languages=[language]
            )

    except HTTPException:
        raise

    except NoTranscriptFound:
        raise HTTPException(
            status_code=404,
            detail="Requested language captions unavailable"
        )

    except TranscriptsDisabled:
        raise HTTPException(
            status_code=404,
            detail="Transcripts are disabled for this video"
        )

    except VideoUnavailable:
        raise HTTPException(
            status_code=404,
            detail="YouTube video is unavailable"
        )

    except (RequestBlocked, IpBlocked):
        raise HTTPException(
            status_code=503,
            detail="YouTube blocked the server IP"
        )

    except Exception:
        logger.exception("Transcript extraction failed")

        raise HTTPException(
            status_code=502,
            detail="Caption provider request failed"
        )

    # Convert Transcript
    rows = result.to_raw_data()

    full_text = " ".join(
        row["text"] for row in rows
    )

    # TXT Output
    if output_format == "txt":
        return PlainTextResponse(
            content=full_text,
            media_type="text/plain"
        )

    # SRT and VTT Output
    if output_format in ("srt", "vtt"):

        separator = "," if output_format == "srt" else "."
        blocks = []

        for index, row in enumerate(rows, 1):

            start = stamp(
                row["start"],
                separator
            )

            end = stamp(
                row["start"] + row["duration"],
                separator
            )

            block = ""

            if output_format == "srt":
                block += f"{index}\n"

            block += (
                f"{start} --> {end}\n"
                f"{row['text']}"
            )

            blocks.append(block)

        content = "\n\n".join(blocks) + "\n"

        if output_format == "vtt":
            content = "WEBVTT\n\n" + content

        return PlainTextResponse(
            content=content,
            media_type=(
                "text/vtt"
                if output_format == "vtt"
                else "text/plain"
            )
        )

    # JSON Output
    return {
        "success": True,
        "video_id": vid,
        "video_url": f"https://www.youtube.com/watch?v={vid}",
        "language": result.language_code,
        "is_generated": result.is_generated,
        "total_segments": len(rows),
        "word_count": len(full_text.split()),
        "transcript": rows,
        "full_text": full_text
    }


# Local Development
if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        app,
        host="0.0.0.0",
        port=8000
    )
