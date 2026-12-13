from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Supabase — used for verifying user sessions and reading/writing their
    # profile (plan, quota).
    supabase_url: str
    supabase_service_key: str

    # Groq — hosts Whisper in the cloud (free tier), so transcription no
    # longer depends on Alaa's local machine being on.
    groq_api_key: str = ""
    groq_summary_model: str = "openai/gpt-oss-20b"
    # Model used to translate transcripts. Empty = same as the summary model.
    groq_translate_model: str = ""
    # Google Analytics 4 measurement id (G-XXXXXXXXXX). Empty = analytics disabled.
    ga_measurement_id: str = ""
    # Optional web search for the AI fact check (https://serper.dev). Empty = model knowledge only.
    serper_api_key: str = ""
    groq_factcheck_model: str = ""
    # Groq built-in web search (same Groq key): first pass, then a stronger retry for unclear claims.
    groq_search_model: str = "groq/compound-mini"
    groq_search_fallback_model: str = "groq/compound"
    pyannote_auth_token: str = ""

    # PayPal Subscriptions — sandbox by default. Empty client_secret means
    # billing endpoints return a clear 501 instead of crashing.
    paypal_env: str = "sandbox"  # "sandbox" or "live"
    paypal_client_id: str = ""
    paypal_client_secret: str = ""
    paypal_plan_creator: str = ""  # P-XXXXXXXXXXXXXXXXXXXX
    paypal_plan_pro: str = ""      # P-XXXXXXXXXXXXXXXXXXXX (legacy plan, kept for existing subscribers)
    paypal_plan_unlimited_monthly: str = ""  # P-XXXXXXXXXXXXXXXXXXXX (7 USD / month)
    paypal_plan_unlimited_yearly: str = ""   # P-XXXXXXXXXXXXXXXXXXXX (59.88 USD / year)
    frontend_url: str = "https://transcribeai.site"

    max_job_seconds: int = 900  # 15 min hard cap per video for the MVP

    # Resend — sends the contact form notification (to Alaa) and the
    # thank-you email (to the visitor). Free tier: 3000 emails/month.
    resend_api_key: str = ""
    contact_notify_email: str = "achahboune@gmail.com"

    class Config:
        env_file = ".env"


settings = Settings()

# Minutes of audio per billing period. "unlimited" is a fair-use cap (80 h).
# "creator" / "pro" are legacy plans: existing subscribers get the same access as "unlimited" (shown as "Pro" on the site).
PLAN_LIMITS_MINUTES = {
    "free": 300,
    "unlimited": 4800,
    "creator": 4800,
    "pro": 4800,
}

# Maximum length of a single video, per plan (seconds).
PLAN_MAX_JOB_SECONDS = {
    "free": 1800,       # 30 min
    "unlimited": 3600,  # 60 min
    "creator": 3600,
    "pro": 3600,
}
