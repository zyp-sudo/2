# Copy this file to scripts/local-env.ps1 and fill in your private key.
# scripts/local-env.ps1 is ignored by git.

# ---- Environment (local development) -----------------------------------
$env:APP_ENV = "development"
# Set to 1 to auto-create 5 dev test accounts on first start:
$env:ENABLE_DEV_SEED = "1"

# Runtime storage (change passwords outside local development).
$env:MYSQL_URL = "mysql+pymysql://root:password@localhost:3307/job_kg?charset=utf8mb4"
$env:NEO4J_URI = "bolt://localhost:7687"
$env:NEO4J_USERNAME = "neo4j"
$env:NEO4J_PASSWORD = "password123"
$env:NEO4J_DATABASE = "neo4j"
$env:JAVA_BACKEND_URL = "http://localhost:8081"

$env:MATCH_AI_ENABLED = "true"
$env:MATCH_AI_PROVIDER = "deepseek"
$env:MATCH_AI_API_KEY = "paste-your-api-key-here"
$env:MATCH_AI_BASE_URL = "https://api.deepseek.com"
$env:MATCH_AI_MODEL = "deepseek-chat"
$env:MATCH_AI_TIMEOUT_SECONDS = "30"

# ---- Email / SMTP (local development) ------------------------------------
# Use capture mode for local dev — verification codes appear in admin panel only.
$env:SMTP_ENABLED = "false"
$env:SMTP_HOST = ""
$env:SMTP_PORT = "587"
$env:SMTP_SECURITY = "starttls"
$env:SMTP_USERNAME = ""
$env:SMTP_AUTH_SECRET = ""
$env:SMTP_FROM_EMAIL = "noreply@talentmatch.local"
$env:SMTP_FROM_NAME = "TalentMatch"
$env:SMTP_REPLY_TO = ""
$env:SMTP_TIMEOUT_SECONDS = "10"
$env:EMAIL_DELIVERY_MODE = "capture"

# Auth encryption — dev defaults work locally, production MUST override
$env:AUTH_ENCRYPTION_KEY = ""
$env:EMAIL_CODE_PEPPER = ""

# Verification code TTL settings
$env:EMAIL_CODE_TTL_SECONDS = "600"
$env:EMAIL_CODE_RESEND_SECONDS = "60"
$env:EMAIL_CODE_MAX_ATTEMPTS = "5"
