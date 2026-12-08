FROM python:3.11-slim

WORKDIR /app

# Install system deps needed by Pillow / Chroma / OpenCLIP
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Install CPU-only PyTorch first so HF Spaces CPU Basic builds quickly without multi-GB CUDA wheels
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch torchvision

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

ENV PYTHONUNBUFFERED=1
ENV HF_HOME=/tmp/hf_cache
ENV ENABLE_OPENCLIP=true

# Pre-cache OpenCLIP ViT-B-32 weights into the image for fast startup
RUN mkdir -p /tmp/hf_cache \
    && python -c "import open_clip; open_clip.create_model_and_transforms('ViT-B-32', pretrained='laion2b_s34b_b79k')" \
    && chmod -R 777 /tmp/hf_cache

COPY app ./app

# Hugging Face Spaces runs containers as UID 1000; ensure data dir is writable
RUN mkdir -p /app/data/private_originals /app/data/private_lost_refs /app/data/redacted /app/data/chroma \
    && chmod -R 777 /app/data

EXPOSE 8000

CMD ["sh", "-c", "python -m app.seed && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
