from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    environment: str = "development"
    database_url: str = "sqlite:///./.data/scholarai.db"
    redis_url: str = ""
    app_url: str = "http://localhost:3000"
    jwt_secret: str = ""
    task_mode: str = "local"
    storage_backend: str = "local"
    storage_path: str = ".data/objects"
    s3_endpoint: str = "http://minio:9000"
    s3_region: str = "us-east-1"
    s3_access_key: str = ""
    s3_secret_key: str = ""
    s3_bucket: str = "scholarai"
    llm_provider: str = "mock"
    llm_api_key: str = ""
    llm_base_url: str = "https://api.openai.com/v1"
    llm_chat_model: str = ""
    llm_embedding_model: str = ""
    embedding_dimensions: int = 1536
    max_upload_mb: int = 15
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "noreply@scholarai.example"
    demo_password: str = ""
    internal_proxy_secret: str = ""
    free_deployment_mode: bool = False
    gemini_api_key: str = ""
    resend_api_key: str = ""
    # Transactional e-mail over HTTPS (Render Free blocks SMTP). MAIL_FROM_EMAIL must be a sender
    # verified with the provider; without an authenticated domain Brevo rewrites a free-mailbox
    # sender to its own authenticated domain.
    brevo_api_key: str = ""
    mail_from_email: str = ""
    mail_from_name: str = "ScholarAI"
    mail_reply_to: str = ""
    # --- Generative AI final project: knowledge base, local models, external data ---
    kb_raw_dir: str = "knowledge/raw"
    kb_manifest: str = "knowledge/sources.yaml"
    kb_catalog: str = "knowledge/catalog.yaml"
    kb_embedding_model: str = "BAAI/bge-small-en-v1.5"
    kb_reranker_model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    kb_default_strategy: str = "semantic"
    kb_candidate_k: int = 30
    kb_context_k: int = 5
    kb_device: str = "cpu"
    # "torch": Sentence-Transformers (local, experiments). "onnx": the same pinned checkpoints via
    # onnxruntime, no PyTorch (512 MB free cloud instance). See app/genai/onnx_encoders.py.
    kb_runtime: str = "torch"
    # onnx runtime only: "fp32" (publisher exports) or "int8" (dynamic int8 of the same exports,
    # for the 512 MB free instance; ml/quantize_encoders.py). kb_onnx_int8_dir overrides the
    # pinned Hugging Face copy with a local folder (testing).
    kb_onnx_precision: str = "fp32"
    kb_onnx_int8_repo: str = "faresfadly/scholarai-onnx-int8-encoders"
    # pinned commit of the published int8 files (ml/hf_publish_encoders.py); sha256 in its manifest
    kb_onnx_int8_revision: str = "9fbfcfe2d82c9777a9a0f59e91ae975329de5c30"
    kb_onnx_int8_dir: str = ""
    llm_local_url: str = "http://127.0.0.1:8088/v1"
    llm_local_model: str = "mlx-community/Qwen2.5-1.5B-Instruct-4bit"
    llm_finetuned_adapter: str = ""
    # "mlx": one mlx_lm.server, adapter applied per request (Apple Silicon, local demo).
    # "llamacpp": two llama.cpp servers on CPU, base and fused fine-tuned GGUF (cloud VM).
    llm_backend: str = "mlx"
    llm_finetuned_url: str = ""
    llm_finetuned_label: str = "scholarai-qlora-checkpoint-500 (fused, GGUF Q8_0)"
    llm_timeout_seconds: float = 120
    # "browser" backend: public WebLLM model repositories (see app/genai/llm.py).
    webllm_base_id: str = "scholarai-qwen2.5-1.5b-base-q4f16_1-MLC"
    webllm_base_url: str = ""
    webllm_finetuned_id: str = "scholarai-qwen2.5-1.5b-ckpt500-q4f16_1-MLC"
    webllm_finetuned_url: str = ""
    # Prebuilt WebLLM WebGPU library for Qwen2 1.5B q4f16_1 (MLC, pinned commit) and its SRI hash.
    webllm_model_lib_url: str = (
        "https://raw.githubusercontent.com/mlc-ai/binary-mlc-llm-libs/"
        "146ed9cd4b4062e967b017fd2291f7106b50599f/web-llm-models/v0_2_87/base/"
        "Qwen2-1.5B-Instruct-q4f16_1_cs1k-webgpu.wasm"
    )
    webllm_model_lib_sri: str = "sha256-FV73NZyFn31kb0xa3FSNd5R12j4xlnAcep1LgoJ1Wag="
    # Optional hosted rewriting of assistant answers (3.0). Any OpenAI-compatible endpoint. Empty key
    # = switched off: the assistant then answers from evidence only. Never used without the student's
    # own consent, and at most hosted_llm_daily_limit times a day so a free quota cannot run over.
    hosted_llm_base_url: str = ""
    hosted_llm_api_key: str = ""
    hosted_llm_model: str = ""
    hosted_llm_provider_name: str = ""
    hosted_llm_daily_limit: int = 300
    openalex_api_key: str = ""
    external_api_timeout_seconds: float = 10
    external_cache_hours: int = 24
    lab_open_to_all: bool = False
    hf_hub_offline: bool = False

    @field_validator("database_url", mode="before")
    @classmethod
    def use_psycopg_driver(cls, value):
        if isinstance(value, str):
            if value.startswith("postgres://"):
                return value.replace("postgres://", "postgresql+psycopg://", 1)
            if value.startswith("postgresql://"):
                return value.replace("postgresql://", "postgresql+psycopg://", 1)
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
