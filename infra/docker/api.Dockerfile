FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PATH="/app/.venv/bin:$PATH"
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr libgl1 libglib2.0-0 && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.12.21 /uv /usr/local/bin/uv
WORKDIR /app
COPY apps/api/pyproject.toml apps/api/uv.lock ./
# "onnx" group: PyTorch-free embeddings/reranking (KB_RUNTIME=onnx) for the 512 MB free instance.
# Compile every module to bytecode at build time. The base image ships none and the app never writes
# any, so without this each cold start recompiled ~1,700 files on 0.1 CPU (~110 s to wake up).
RUN UV_COMPILE_BYTECODE=1 uv sync --frozen --no-dev --group onnx --python /usr/local/bin/python \
    && python -m compileall -q /usr/local/lib/python3.12
COPY apps/api/ ./
RUN python -m compileall -q app alembic
# Bake the pinned ONNX encoder exports into the image so a running server needs no model download.
ENV HF_HOME=/app/.hf
# both precisions, at their pinned revisions: KB_ONNX_PRECISION then switches with no download
RUN python -c "from app.genai.onnx_encoders import ONNX_MODELS, fetch; [fetch(m, p) for m in ONNX_MODELS for p in ('fp32', 'int8')]"
RUN useradd --create-home --uid 10001 scholar && mkdir -p .data && chown -R scholar:scholar /app
USER scholar
EXPOSE 8000
CMD ["uvicorn","app.main:app","--host","0.0.0.0","--port","8000","--no-proxy-headers"]
