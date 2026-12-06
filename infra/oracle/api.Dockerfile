# ScholarAI 2.0 API with the generative-AI stack, for the Arm (aarch64) cloud VM.
# Same application code as the Render image, plus the `genai` dependency group (CPU PyTorch and
# sentence-transformers) and the retrieval models baked in, so the container runs offline.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PATH="/app/.venv/bin:$PATH" \
    HF_HOME=/opt/hf OMP_NUM_THREADS=2 TOKENIZERS_PARALLELISM=false
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr libgl1 libglib2.0-0 curl \
    && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.12.21 /uv /usr/local/bin/uv
WORKDIR /app
COPY apps/api/pyproject.toml apps/api/uv.lock ./
RUN uv sync --frozen --no-dev --group genai --python /usr/local/bin/python
# Retrieval models used by the pipeline and the AI Lab (embeddings: bge-small default, e5-small
# comparison; reranker: MiniLM cross-encoder default).
RUN python -c "from sentence_transformers import SentenceTransformer, CrossEncoder; \
SentenceTransformer('BAAI/bge-small-en-v1.5'); SentenceTransformer('intfloat/e5-small-v2'); \
CrossEncoder('cross-encoder/ms-marco-MiniLM-L-6-v2')"
COPY apps/api/ ./
# Files the AI Lab reads at runtime (training run log, config, dataset card and SFT samples).
# genai.py resolves ML_ROOT as /app/../../ml, i.e. /ml.
COPY ml/runs /ml/runs
COPY ml/config /ml/config
COPY ml/data /ml/data
COPY infra/oracle/start-api.sh /app/infra-start.sh
RUN useradd --create-home --uid 10001 scholar && mkdir -p .data \
    && chown -R scholar:scholar /app /opt/hf
USER scholar
ENV HF_HUB_OFFLINE=1
EXPOSE 8000
CMD ["/app/infra-start.sh"]
