"""
TranscribeAI — Render orchestrator.

1. Authenticates the user via their Supabase session token and checks quota.
2. Downloads video audio via yt-dlp.
3. Sends audio to Groq-hosted Whisper for transcription.
4. Returns the transcript and updates the user's quota usage.
"""

import asyncio
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException, Depends, Request
from fastapi.exception_handlers import http_exception_handler as _default_http_handler
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from starlette.exceptions import HTTPException as StarletteHTTPException
from fastapi.responses import FileResponse, PlainTextResponse, RedirectResponse, Response
from pydantic import BaseModel, Field, HttpUrl

from .config import settings, PLAN_LIMITS_MINUTES, PLAN_MAX_JOB_SECONDS
from .downloader import (
    TMP_DIR,
    convert_media_file,
    download_audio,
    detect_platform,
    cleanup_job_dir,
    DownloadError,
)
from .groq_transcriber import (
    LANGUAGE_NAMES,
    transcribe_audio,
    translate_result,
    summarize_transcript,
    check_groq_alive,
    groq_configured,
    TranscriptionError,
)
from .auth import get_current_user, get_profile, update_minutes_used
from .billing import router as billing_router
from .apikeys import create_key, list_keys, revoke_key
from .factcheck import run_fact_check, rate_limited as fact_rate_limited
from .contact import router as contact_router
from .features import (
    clean_dictionary,
    has_plan,
    normalize_segments,
    plan_capabilities,
    transcript_to_docx,
    transcript_to_pdf,
    transcript_to_srt,
    transcript_to_vtt,
)

app = FastAPI(title="TranscribeAI Orchestrator")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://transcribeai.site",
        "https://www.transcribeai.site",
        "http://localhost:8080",
        "http://127.0.0.1:8080",
    ],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Compress HTML/JSON/CSS responses (big win on mobile connections).
app.add_middleware(GZipMiddleware, minimum_size=800)


@app.middleware("http")
async def security_and_cache_headers(request: Request, call_next):
    response = await call_next(request)

    # Conditional requests: answer 304 when the browser already has the current file.
    etag = response.headers.get("etag")
    inm = request.headers.get("if-none-match")
    if (
        etag and inm and response.status_code == 200
        and request.method in ("GET", "HEAD")
        and etag in [x.strip() for x in inm.split(",")]
    ):
        not_modified = Response(status_code=304)
        for name in ("etag", "last-modified"):
            if name in response.headers:
                not_modified.headers[name] = response.headers[name]
        not_modified.headers["Cache-Control"] = response.headers.get("cache-control", "no-cache")
        return not_modified

    h = response.headers
    h.setdefault("X-Content-Type-Options", "nosniff")
    h.setdefault("X-Frame-Options", "SAMEORIGIN")
    h.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    h.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    if request.headers.get("x-forwarded-proto") == "https":
        h.setdefault("Strict-Transport-Security", "max-age=31536000")
    path = request.url.path
    if "Cache-Control" not in h:
        if path.startswith("/api/"):
            h["Cache-Control"] = "no-store"
        elif path.startswith("/fonts/"):
            h["Cache-Control"] = "public, max-age=31536000, immutable"
        elif path.endswith((".png", ".ico", ".svg", ".webmanifest")):
            h["Cache-Control"] = "public, max-age=604800"
        elif path.endswith((".css", ".js", ".txt", ".xml")):
            h["Cache-Control"] = "public, max-age=3600"
        else:
            h["Cache-Control"] = "no-cache"  # revalidate (ETag -> 304): new deploys show up at once
    return response


@app.exception_handler(StarletteHTTPException)
async def custom_http_exception_handler(request: Request, exc: StarletteHTTPException):
    """Friendly HTML 404 page for visitors; JSON errors stay JSON for the API."""
    if (
        exc.status_code == 404
        and not request.url.path.startswith("/api")
        and "text/html" in request.headers.get("accept", "")
    ):
        page = FRONTEND_DIR / "404.html"
        if page.exists():
            return FileResponse(str(page), status_code=404, media_type="text/html; charset=utf-8")
    return await _default_http_handler(request, exc)

app.include_router(billing_router)
app.include_router(contact_router)


# ---------------------------------------------------------------------------
# Frontend and SEO pages
# ---------------------------------------------------------------------------

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"

# Max simultaneous downloads/conversions (the Oracle VM has 1 CPU core).
DOWNLOAD_SEMAPHORE = asyncio.Semaphore(2)

# File upload limits (bytes) per plan, and accepted extensions.
UPLOAD_MAX_BYTES = {
    "free": 200 * 1024 * 1024,        # 200 MB
    "unlimited": 1024 * 1024 * 1024,  # 1 GB
    "creator": 1024 * 1024 * 1024,
    "pro": 1024 * 1024 * 1024,
}
ALLOWED_UPLOAD_EXT = {
    ".mp3", ".wav", ".m4a", ".aac", ".ogg", ".oga", ".opus", ".flac", ".wma",
    ".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".3gp", ".mpeg", ".mpg",
}

SEO_PAGES = [
    "tiktok-transcription",
    "instagram-transcription",
    "video-to-text",
    "audio-to-text",
    "ai-subtitle-generator",
    "arabic-transcription",
    "french-transcription",
    "darija-transcription",
]


SEGMENT_PAGES = ["video-agencies", "creators", "automation"]

BLOG_POSTS = [
    "how-to-transcribe-a-tiktok-video",
    "how-to-transcribe-an-instagram-reel",
    "how-to-create-srt-subtitles-from-a-video",
    "audio-to-text-tips-for-accurate-transcripts",
    "how-to-transcribe-moroccan-darija-audio",
]


@app.get("/robots.txt", response_class=PlainTextResponse)
def robots_txt():
    return (
        "User-agent: *\n"
        "Allow: /\n"
        "Disallow: /api/\n"
        "Disallow: /auth/\n"
        "Sitemap: https://transcribeai.site/sitemap.xml\n"
    )


def _lastmod(rel_file: str) -> str | None:
    f = FRONTEND_DIR / rel_file
    if not f.exists():
        return None
    return datetime.fromtimestamp(f.stat().st_mtime, tz=timezone.utc).strftime("%Y-%m-%d")


@app.get("/sitemap.xml", response_class=Response)
def sitemap_xml():
    base = "https://transcribeai.site"
    urls = [
        (f"{base}/", "weekly", "1.0", "index.html"),
        *[(f"{base}/seo/{slug}.html", "monthly", "0.8", f"seo/{slug}.html") for slug in SEO_PAGES],
        *[(f"{base}/for/{slug}", "monthly", "0.7", f"for/{slug}.html") for slug in SEGMENT_PAGES],
        (f"{base}/blog/", "weekly", "0.7", "blog/index.html"),
        *[(f"{base}/blog/{slug}.html", "monthly", "0.6", f"blog/{slug}.html") for slug in BLOG_POSTS],
        (f"{base}/api-docs", "monthly", "0.5", "api-docs.html"),
        (f"{base}/privacy", "yearly", "0.3", "privacy.html"),
        (f"{base}/terms", "yearly", "0.3", "terms.html"),
    ]

    body = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for loc, changefreq, priority, rel_file in urls:
        lastmod = _lastmod(rel_file)
        body.append(
            "  <url>"
            f"<loc>{loc}</loc>"
            + (f"<lastmod>{lastmod}</lastmod>" if lastmod else "")
            + f"<changefreq>{changefreq}</changefreq>"
            f"<priority>{priority}</priority>"
            "</url>"
        )
    body.append("</urlset>")

    return Response(
        content="\n".join(body) + "\n",
        media_type="application/xml",
    )


@app.api_route("/", methods=["GET", "HEAD"])
def serve_index():
    page = FRONTEND_DIR / "index.html"

    if not page.exists():
        raise HTTPException(
            status_code=404,
            detail="Frontend index.html not found.",
        )

    return FileResponse(str(page))


@app.get("/seo.css")
def serve_seo_css():
    page = FRONTEND_DIR / "seo.css"

    if not page.exists():
        raise HTTPException(
            status_code=404,
            detail="SEO stylesheet not found.",
        )

    return FileResponse(
        str(page),
        media_type="text/css",
    )


@app.get("/og-image.png")
def serve_og_image():
    page = FRONTEND_DIR / "og-image.png"
    if not page.exists():
        raise HTTPException(status_code=404, detail="Image not found.")
    return FileResponse(str(page), media_type="image/png")


def _serve_static_page(name: str):
    page = FRONTEND_DIR / f"{name}.html"
    if not page.exists():
        raise HTTPException(status_code=404, detail="Page not found.")
    return FileResponse(str(page), media_type="text/html; charset=utf-8")


@app.get("/for/{slug}")
@app.get("/for/{slug}/")
def segment_page(slug: str):
    if slug not in SEGMENT_PAGES:
        raise HTTPException(status_code=404, detail="Page not found.")
    page = FRONTEND_DIR / "for" / f"{slug}.html"
    if not page.exists():
        raise HTTPException(status_code=404, detail="Page not found.")
    return FileResponse(str(page), media_type="text/html; charset=utf-8")


_ROOT_FILES = {
    "favicon.ico": "image/x-icon",
    "apple-touch-icon.png": "image/png",
    "icon-192.png": "image/png",
    "icon-512.png": "image/png",
    "site.webmanifest": "application/manifest+json",
    "llms.txt": "text/plain; charset=utf-8",
    "consent.js": "application/javascript; charset=utf-8",
}


def _make_root_handler(filename: str, media_type: str):
    def handler():
        f = FRONTEND_DIR / filename
        if not f.exists():
            raise HTTPException(status_code=404, detail="Not found.")
        return FileResponse(str(f), media_type=media_type)
    return handler


for _name, _media in _ROOT_FILES.items():
    app.add_api_route(f"/{_name}", _make_root_handler(_name, _media), methods=["GET", "HEAD"], include_in_schema=False)


@app.get("/fonts/{filename}")
def serve_font(filename: str):
    if not re.fullmatch(r"[a-z0-9.\-]+\.woff2", filename):
        raise HTTPException(status_code=404, detail="Not found.")
    f = FRONTEND_DIR / "fonts" / filename
    if not f.exists():
        raise HTTPException(status_code=404, detail="Not found.")
    return FileResponse(str(f), media_type="font/woff2")


@app.get("/api/public-config")
def public_config():
    """Non-secret settings the web page needs (analytics id)."""
    return {"ga_id": settings.ga_measurement_id or ""}


@app.get("/privacy")
@app.get("/privacy/")
def privacy_page():
    return _serve_static_page("privacy")


@app.get("/terms")
@app.get("/terms/")
def terms_page():
    return _serve_static_page("terms")


@app.get("/favicon.svg")
def serve_favicon():
    page = FRONTEND_DIR / "favicon.svg"

    if not page.exists():
        raise HTTPException(
            status_code=404,
            detail="Favicon not found.",
        )

    return FileResponse(
        str(page),
        media_type="image/svg+xml",
    )


def serve_blog_page(name: str):
    page = FRONTEND_DIR / "blog" / f"{name}.html"

    if not page.exists():
        raise HTTPException(status_code=404, detail="Blog page not found.")

    return FileResponse(
        str(page),
        media_type="text/html; charset=utf-8",
    )


@app.get("/blog")
@app.get("/blog/")
def blog_index():
    return serve_blog_page("index")


@app.get("/blog/{slug}.html")
def blog_post(slug: str):
    if slug not in BLOG_POSTS:
        raise HTTPException(status_code=404, detail="Blog page not found.")
    return serve_blog_page(slug)


def serve_seo_page(slug: str):
    page = FRONTEND_DIR / "seo" / f"{slug}.html"

    if not page.exists():
        raise HTTPException(
            status_code=404,
            detail=f"SEO page not found: {slug}",
        )

    return FileResponse(
        str(page),
        media_type="text/html; charset=utf-8",
    )


@app.get("/seo/youtube-transcription.html")
def youtube_transcription_removed():
    # YouTube is no longer supported: permanently redirect the old SEO URL.
    return RedirectResponse(url="/", status_code=301)


@app.get("/seo/tiktok-transcription.html")
def tiktok_transcription():
    return serve_seo_page("tiktok-transcription")


@app.get("/seo/instagram-transcription.html")
def instagram_transcription():
    return serve_seo_page("instagram-transcription")


@app.get("/seo/video-to-text.html")
def video_to_text():
    return serve_seo_page("video-to-text")


@app.get("/seo/audio-to-text.html")
def audio_to_text():
    return serve_seo_page("audio-to-text")


@app.get("/seo/ai-subtitle-generator.html")
def ai_subtitle_generator():
    return serve_seo_page("ai-subtitle-generator")


@app.get("/seo/arabic-transcription.html")
def arabic_transcription():
    return serve_seo_page("arabic-transcription")


@app.get("/seo/french-transcription.html")
def french_transcription():
    return serve_seo_page("french-transcription")


@app.get("/seo/darija-transcription.html")
def darija_transcription():
    return serve_seo_page("darija-transcription")


# ---------------------------------------------------------------------------
# API models
# ---------------------------------------------------------------------------

def parse_source_language(source: str | None) -> tuple[str, bool]:
    """Spoken-language hint from the UI/API -> (whisper language code, darija mode)."""
    s = (source or "auto").strip().lower()
    if s == "darija":
        return "ar", True
    if s in LANGUAGE_NAMES:
        return s, False
    return "auto", False


class TranscribeRequest(BaseModel):
    url: HttpUrl
    language: str = "auto"          # OUTPUT language ("auto" = no translation)
    source_language: str = "auto"   # spoken language: "auto", "darija" or a code
    dictionary: str = Field(default="", max_length=4000)


class TextRequest(BaseModel):
    transcript: str = Field(min_length=1, max_length=200000)
    language: str = "auto"
    segments: list[dict] = Field(default_factory=list)
    dictionary: str = Field(default="", max_length=4000)


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------

@app.api_route("/api/health", methods=["GET", "HEAD"])
def health():
    return {"status": "ok"}


@app.get("/api/whisper-status")
async def whisper_status():
    """Returns the live availability of the transcription service."""
    if not groq_configured():
        return {
            "available": False,
            "reason": "Transcription is not configured yet.",
        }

    alive = await check_groq_alive()

    return {
        "available": alive,
        "reason": (
            None
            if alive
            else "Transcription service is temporarily unreachable."
        ),
    }


@app.get("/api/me")
async def me(user=Depends(get_current_user)):
    profile = await get_profile(user["id"])
    limit = PLAN_LIMITS_MINUTES.get(
        profile.get("plan", "free"),
        30,
    )

    return {
        "email": profile.get("email"),
        "plan": profile.get("plan", "free"),
        "minutes_used_this_period": profile.get(
            "minutes_used_this_period",
            0,
        ),
        "minutes_limit": limit,
        "capabilities": plan_capabilities(
            profile.get("plan", "free")
        ),
    }


class KeyCreate(BaseModel):
    name: str = Field(default="My key", max_length=60)


def _require_session(user: dict) -> None:
    if user.get("auth") == "api_key":
        raise HTTPException(status_code=403, detail="API keys cannot manage API keys.")


@app.get("/api/keys")
async def api_keys_list(user=Depends(get_current_user)):
    _require_session(user)
    return {"keys": await list_keys(user["id"])}


@app.post("/api/keys")
async def api_keys_create(payload: KeyCreate, user=Depends(get_current_user)):
    _require_session(user)
    profile = await get_profile(user["id"])
    if not has_plan(profile.get("plan", "free"), "creator"):
        raise HTTPException(
            status_code=402,
            detail="API access is available on the Pro plan.",
        )
    return await create_key(user["id"], payload.name.strip() or "My key")


@app.delete("/api/keys/{key_id}")
async def api_keys_revoke(key_id: str, user=Depends(get_current_user)):
    _require_session(user)
    await revoke_key(user["id"], key_id)
    return {"revoked": True}


@app.get("/api-docs")
@app.get("/api-docs/")
def api_docs():
    page = FRONTEND_DIR / "api-docs.html"
    if not page.exists():
        raise HTTPException(status_code=404, detail="Not found.")
    return FileResponse(str(page), media_type="text/html; charset=utf-8")


@app.get("/api/capabilities")
async def capabilities(user=Depends(get_current_user)):
    profile = await get_profile(user["id"])

    return {
        "plan": profile.get("plan", "free"),
        "capabilities": plan_capabilities(
            profile.get("plan", "free")
        ),
    }


@app.post("/api/transcribe")
@app.post("/api/v1/transcribe")
async def transcribe(
    payload: TranscribeRequest,
    user=Depends(get_current_user),
):
    # 1. Load profile and enforce quota.
    profile = await get_profile(user["id"])

    plan = profile.get("plan", "free")
    minutes_used = profile.get(
        "minutes_used_this_period",
        0,
    )
    minutes_limit = PLAN_LIMITS_MINUTES.get(
        plan,
        30,
    )

    if minutes_used >= minutes_limit:
        raise HTTPException(
            status_code=402,
            detail=(
                f"You've used your {minutes_limit} min/month "
                f"on the {plan} plan. Upgrade to Pro to continue."
            ),
        )

    if not groq_configured():
        raise HTTPException(
            status_code=503,
            detail=(
                "Transcription is temporarily unavailable. "
                "Please try again shortly."
            ),
        )

    dictionary = clean_dictionary(payload.dictionary)

    if dictionary and not has_plan(plan, "creator"):
        raise HTTPException(
            status_code=402,
            detail=(
                "Custom dictionary is available on "
                "the Pro plan."
            ),
        )

    # 2. Download audio, limited by the remaining quota.
    url = str(payload.url)
    platform = detect_platform(url)
    job_dir = None

    if platform == "youtube":
        raise HTTPException(
            status_code=400,
            detail=(
                "YouTube links are not supported. Use a public TikTok, "
                "Instagram, Facebook or X video link."
            ),
        )

    remaining_minutes = minutes_limit - minutes_used
    max_seconds = min(
        PLAN_MAX_JOB_SECONDS.get(plan, settings.max_job_seconds),
        int(remaining_minutes * 60),
    )

    try:
        # Run the blocking yt-dlp/ffmpeg download in a worker thread so the
        # server stays responsive, and allow only a few at once (1 CPU core).
        async with DOWNLOAD_SEMAPHORE:
            download = await asyncio.to_thread(
                download_audio,
                url,
                max_duration_seconds=max_seconds,
            )

        job_dir = download["job_dir"]

        # 3. Transcribe via Groq.
        # The language picker is the OUTPUT language: Whisper always detects the
        # spoken language, then the text is translated if a language was chosen.
        src_lang, darija = parse_source_language(payload.source_language)
        result = await transcribe_audio(
            download["wav_path"],
            language=src_lang,
            dictionary=dictionary,
            darija=darija,
        )
        result = await translate_result(result, payload.language)

        # 4. Update quota usage.
        actual_duration = (
            result.get("duration")
            or download.get("duration_seconds")
            or 0
        )

        new_total = minutes_used + (actual_duration / 60.0)

        await update_minutes_used(
            user["id"],
            new_total,
        )

        return {
            "transcript": result["text"],
            "detected_language": result.get("detected_language"),
            "output_language": result.get("output_language"),
            "translated": result.get("translated", False),
            "translation_error": result.get("translation_error"),
            "platform": platform,
            "duration_seconds": actual_duration,
            "segments": result.get("segments", []),
            "dictionary_terms": dictionary,
            "minutes_used_this_period": round(new_total, 2),
            "minutes_limit": minutes_limit,
        }

    except DownloadError as e:
        raise HTTPException(
            status_code=400,
            detail=str(e),
        )

    except TranscriptionError as e:
        raise HTTPException(
            status_code=502,
            detail=str(e),
        )

    finally:
        if job_dir:
            cleanup_job_dir(job_dir)


@app.post("/api/v1/transcribe-file")
async def transcribe_file(
    request: Request,
    language: str = "auto",
    filename: str = "",
    source_language: str = "auto",
    user=Depends(get_current_user),
):
    """Transcribe an uploaded audio/video file. The file is sent as the raw
    request body (application/octet-stream) so we can enforce size limits
    while streaming it to disk."""
    profile = await get_profile(user["id"])
    plan = profile.get("plan", "free")
    minutes_used = profile.get("minutes_used_this_period", 0)
    minutes_limit = PLAN_LIMITS_MINUTES.get(plan, 30)

    if minutes_used >= minutes_limit:
        raise HTTPException(
            status_code=402,
            detail=(
                f"You've used your {minutes_limit} min/month "
                f"on the {plan} plan. Upgrade to Pro to continue."
            ),
        )
    if not groq_configured():
        raise HTTPException(
            status_code=503,
            detail="Transcription is temporarily unavailable. Please try again shortly.",
        )

    ext = Path(filename or "").suffix.lower()
    if ext not in ALLOWED_UPLOAD_EXT:
        raise HTTPException(
            status_code=400,
            detail="Unsupported file type. Upload MP3, WAV, M4A, MP4, MOV, MKV, WEBM or a similar audio/video file.",
        )

    max_bytes = UPLOAD_MAX_BYTES.get(plan, UPLOAD_MAX_BYTES["free"])
    max_mb = max_bytes // (1024 * 1024)
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"File too large. The {plan} plan accepts uploads up to {max_mb} MB.",
        )

    remaining_minutes = minutes_limit - minutes_used
    max_seconds = min(
        PLAN_MAX_JOB_SECONDS.get(plan, settings.max_job_seconds),
        int(remaining_minutes * 60),
    )

    job_dir = TMP_DIR / str(uuid.uuid4())
    job_dir.mkdir(parents=True, exist_ok=True)
    src_path = job_dir / f"upload{ext}"

    try:
        # Stream the body to disk, enforcing the size limit as we go.
        total = 0
        buffer = bytearray()
        with open(src_path, "wb") as out:
            async for chunk in request.stream():
                total += len(chunk)
                if total > max_bytes:
                    raise HTTPException(
                        status_code=413,
                        detail=f"File too large. The {plan} plan accepts uploads up to {max_mb} MB.",
                    )
                buffer.extend(chunk)
                if len(buffer) >= 1024 * 1024:
                    await asyncio.to_thread(out.write, bytes(buffer))
                    buffer.clear()
            if buffer:
                await asyncio.to_thread(out.write, bytes(buffer))
        if total == 0:
            raise HTTPException(status_code=400, detail="The uploaded file is empty.")

        async with DOWNLOAD_SEMAPHORE:
            converted = await asyncio.to_thread(
                convert_media_file, str(src_path), max_duration_seconds=max_seconds
            )

        src_lang, darija = parse_source_language(source_language)
        result = await transcribe_audio(
            converted["wav_path"], language=src_lang, dictionary=None, darija=darija
        )
        result = await translate_result(result, language)

        actual_duration = result.get("duration") or converted.get("duration_seconds") or 0
        new_total = minutes_used + (actual_duration / 60.0)
        await update_minutes_used(user["id"], new_total)

        return {
            "transcript": result["text"],
            "detected_language": result.get("detected_language"),
            "output_language": result.get("output_language"),
            "translated": result.get("translated", False),
            "translation_error": result.get("translation_error"),
            "platform": "upload",
            "duration_seconds": actual_duration,
            "segments": result.get("segments", []),
            "dictionary_terms": [],
            "minutes_used_this_period": round(new_total, 2),
            "minutes_limit": minutes_limit,
        }

    except DownloadError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except TranscriptionError as e:
        raise HTTPException(status_code=502, detail=str(e))
    finally:
        cleanup_job_dir(str(job_dir))


class FactCheckRequest(BaseModel):
    transcript: str = Field(min_length=20, max_length=200000)
    language: str = "auto"


@app.post("/api/fact-check")
@app.post("/api/v1/fact-check")
async def fact_check(payload: FactCheckRequest, user=Depends(get_current_user)):
    profile = await get_profile(user["id"])
    plan = profile.get("plan", "free")
    if not has_plan(plan, "creator"):
        raise HTTPException(
            status_code=402,
            detail="AI fact check is available on the Pro plan.",
        )
    if not groq_configured():
        raise HTTPException(
            status_code=503,
            detail="Fact check is temporarily unavailable. Please try again shortly.",
        )
    if fact_rate_limited(user["id"]):
        raise HTTPException(
            status_code=429,
            detail="Fact check limit reached (10 per hour). Please try again later.",
            headers={"Retry-After": "600"},
        )
    try:
        return await run_fact_check(payload.transcript, payload.language)
    except TranscriptionError as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.post("/api/summary")
@app.post("/api/v1/summary")
async def summary(
    payload: TextRequest,
    user=Depends(get_current_user),
):
    profile = await get_profile(user["id"])
    plan = profile.get("plan", "free")

    if not has_plan(plan, "creator"):
        raise HTTPException(
            status_code=402,
            detail=(
                "AI summaries are available on "
                "the Pro plan."
            ),
        )

    try:
        result = await summarize_transcript(
            payload.transcript,
            payload.language,
        )

    except TranscriptionError as e:
        raise HTTPException(
            status_code=502,
            detail=str(e),
        )

    return {"summary": result}


@app.post("/api/export/{file_format}")
@app.post("/api/v1/export/{file_format}")
async def export_transcript(
    file_format: str,
    payload: TextRequest,
    user=Depends(get_current_user),
):
    profile = await get_profile(user["id"])
    plan = profile.get("plan", "free")

    file_format = file_format.lower()

    allowed = {
        "txt",
        "docx",
        "pdf",
        "srt",
        "vtt",
    }

    if file_format not in allowed:
        raise HTTPException(
            status_code=400,
            detail="Supported formats are TXT, DOCX, PDF, SRT, and VTT.",
        )

    if file_format != "txt" and not has_plan(plan, "creator"):
        raise HTTPException(
            status_code=402,
            detail=(
                "This export format is available on "
                "the Pro plan."
            ),
        )

    segments = normalize_segments(
        payload.segments,
        payload.transcript,
    )

    diarized = False

    if file_format == "txt":
        body = payload.transcript.encode("utf-8")
        media_type = "text/plain; charset=utf-8"

    elif file_format == "srt":
        body = transcript_to_srt(
            segments,
            diarized,
        ).encode("utf-8")
        media_type = "application/x-subrip"

    elif file_format == "vtt":
        body = transcript_to_vtt(
            segments,
            diarized,
        ).encode("utf-8")
        media_type = "text/vtt; charset=utf-8"

    elif file_format == "pdf":
        body = transcript_to_pdf(payload.transcript)
        media_type = "application/pdf"

    else:
        body = transcript_to_docx(payload.transcript)
        media_type = (
            "application/vnd.openxmlformats-officedocument."
            "wordprocessingml.document"
        )

    return Response(
        content=body,
        media_type=media_type,
        headers={
            "Content-Disposition": (
                f'attachment; filename="transcribeai-transcript.{file_format}"'
            )
        },
    )
