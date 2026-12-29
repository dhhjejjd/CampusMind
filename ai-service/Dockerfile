# syntax=docker/dockerfile:1.7
FROM python:3.11-slim-bookworm AS build
RUN apt-get update && apt-get install -y --no-install-recommends g++ && rm -rf /var/lib/apt/lists/*
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
COPY requirements.txt /tmp/requirements.txt
COPY requirements-optional.txt /tmp/requirements-optional.txt
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install --index-url https://download.pytorch.org/whl/cpu torch==2.5.1+cpu torchvision==0.20.1+cpu \
    && pip install numpy==1.26.4 cython setuptools wheel \
    && pip install -r /tmp/requirements.txt -r /tmp/requirements-optional.txt
FROM python:3.11-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends \
    antiword libgomp1 libgl1 libglib2.0-0 tesseract-ocr tesseract-ocr-chi-sim \
    && tesseract --list-langs | grep -qx chi_sim \
    && rm -rf /var/lib/apt/lists/* && useradd -m -u 10001 campus && install -d -m 700 -o campus /data /vault
COPY --from=build /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 HF_HUB_OFFLINE=1 OMP_NUM_THREADS=2 MALLOC_ARENA_MAX=2
WORKDIR /app
COPY app.py app_runtime.py portable.py backends.py content.py face.py face_handlers.py face_ticket.py graph_rag.py graph_index.py graph_parsing.py graph_ranking.py graph_semantics.py image_extract.py ocr.cjs knowledge.py knowledge_verify.py preflight.py store.py tts.py worker.py ./
COPY policy_guard.py policy_snapshot.py policy_graph.json ./
USER 10001
HEALTHCHECK --interval=2s --timeout=3s --start-period=10s CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/health',timeout=2)"
CMD ["uvicorn","app:app","--host","0.0.0.0","--port","8000","--loop","uvloop","--http","httptools","--no-access-log","--limit-concurrency","32"]
