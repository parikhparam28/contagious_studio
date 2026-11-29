FROM python:3.12-slim

WORKDIR /app

# Install FFmpeg and runtime libraries for OpenCV/Pillow media rendering
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    libgl1 \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml README.md main.py ./
COPY src ./src
COPY data ./data
COPY configs ./configs
COPY migrations ./migrations

RUN pip install --no-cache-dir \
    pandas>=2.0.0 \
    numpy>=1.24.0 \
    scipy>=1.10.0 \
    pydantic>=2.0.0 \
    pyarrow>=14.0.0 \
    httpx>=0.27.0 \
    pillow>=10.0.0 \
    opencv-python-headless>=4.9.0

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/healthz')"

CMD ["python3", "main.py", "--dashboard", "--port", "8080"]
