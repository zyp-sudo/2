import os
from functools import lru_cache

from pydantic import BaseModel


class Settings(BaseModel):
    # ---- application ---------------------------------------------------
    app_name: str = "人岗智能匹配与能力图谱系统"
    app_name_en: str = "XH-202621 Talent-Match Intelligent Assessment System"

    # ---- MySQL ---------------------------------------------------------
    mysql_url: str = os.getenv(
        "MYSQL_URL",
        "mysql+pymysql://root:password@localhost:3307/job_kg?charset=utf8mb4",
    )

    # ---- Neo4j ---------------------------------------------------------
    neo4j_uri: str = os.getenv("NEO4J_URI", "bolt://localhost:7688")
    neo4j_username: str = os.getenv("NEO4J_USERNAME", "neo4j")
    neo4j_password: str = os.getenv("NEO4J_PASSWORD", "password123")
    neo4j_database: str = os.getenv("NEO4J_DATABASE", "neo4j")
    graph_node_limit: int = int(os.getenv("GRAPH_NODE_LIMIT", "160"))

    # ---- Java proxy ----------------------------------------------------
    java_backend_url: str = os.getenv("JAVA_BACKEND_URL", "http://localhost:8081")
    proxy_timeout: int = int(os.getenv("PROXY_TIMEOUT", "60"))

    # ---- Elasticsearch -------------------------------------------------
    es_hosts: list[str] = [os.getenv("ES_HOST", "http://localhost:9200")]
    es_username: str | None = os.getenv("ES_USERNAME")
    es_password: str | None = os.getenv("ES_PASSWORD")
    es_verify_certs: bool = os.getenv("ES_VERIFY_CERTS", "false").lower() == "true"

    # ---- Batch sync ----------------------------------------------------
    sync_batch_size: int = int(os.getenv("SYNC_BATCH_SIZE", "800"))

    # ---- Milvus --------------------------------------------------------
    milvus_uri: str = os.getenv("MILVUS_URI", "http://localhost:19530")
    milvus_token: str = os.getenv("MILVUS_TOKEN", "")
    milvus_collection: str = os.getenv("MILVUS_COLLECTION", "talent_profiles")
    milvus_evidence_collection: str = os.getenv("MILVUS_EVIDENCE_COLLECTION", "talent_evidence")
    talent_vector_dim: int = int(os.getenv("TALENT_VECTOR_DIM", "128"))

    # ---- AI Hub -------------------------------------------------------
    ai_proxy_timeout: int = int(os.getenv("AI_PROXY_TIMEOUT", "120"))

    # ---- Auth & environment --------------------------------------------
    app_env: str = os.getenv("APP_ENV", "production")
    enable_dev_seed: bool = os.getenv("ENABLE_DEV_SEED", "0") == "1"
    admin_email: str | None = os.getenv("ADMIN_EMAIL")
    admin_password: str | None = os.getenv("ADMIN_PASSWORD")

    # ---- Email / SMTP --------------------------------------------------
    smtp_enabled: bool = os.getenv("SMTP_ENABLED", "false").lower() == "true"
    smtp_host: str = os.getenv("SMTP_HOST", "smtp.example.com")
    smtp_port: int = int(os.getenv("SMTP_PORT", "587"))
    smtp_security: str = os.getenv("SMTP_SECURITY", "starttls")  # ssl | starttls
    smtp_username: str = os.getenv("SMTP_USERNAME", "")
    smtp_auth_secret: str = os.getenv("SMTP_AUTH_SECRET", "")
    smtp_from_email: str = os.getenv("SMTP_FROM_EMAIL", "noreply@talentmatch.local")
    smtp_from_name: str = os.getenv("SMTP_FROM_NAME", "TalentMatch")
    smtp_reply_to: str = os.getenv("SMTP_REPLY_TO", "")
    smtp_timeout_seconds: int = int(os.getenv("SMTP_TIMEOUT_SECONDS", "10"))
    email_delivery_mode: str = os.getenv("EMAIL_DELIVERY_MODE", "smtp")  # smtp | capture

    # ---- Auth Encryption / Crypto --------------------------------------
    auth_encryption_key: str = os.getenv(
        "AUTH_ENCRYPTION_KEY",
        # Development fallback — production MUST override
        "xh202621-auth-encryption-dev-key-change-in-production!!"[:32]
        .ljust(32, "x").encode().hex() if os.getenv("APP_ENV", "production") != "production"
        else "",
    )
    email_code_pepper: str = os.getenv("EMAIL_CODE_PEPPER", "")
    email_code_ttl_seconds: int = int(os.getenv("EMAIL_CODE_TTL_SECONDS", "600"))
    email_code_resend_seconds: int = int(os.getenv("EMAIL_CODE_RESEND_SECONDS", "60"))
    email_code_max_attempts: int = int(os.getenv("EMAIL_CODE_MAX_ATTEMPTS", "5"))

    # ---- Company Agent (external intelligent scoring adapter) ---------
    company_agent_enabled: bool = (
        os.getenv("COMPANY_AGENT_ENABLED", "false").lower() == "true"
    )
    company_agent_base_url: str = os.getenv("COMPANY_AGENT_BASE_URL", "")
    company_agent_api_key: str = os.getenv("COMPANY_AGENT_API_KEY", "")
    company_agent_timeout_seconds: int = int(
        os.getenv("COMPANY_AGENT_TIMEOUT_SECONDS", "30")
    )
    company_agent_max_retries: int = int(
        os.getenv("COMPANY_AGENT_MAX_RETRIES", "1")
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
