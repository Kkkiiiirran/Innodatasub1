FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

RUN apt-get update && apt-get install -y --no-install-recommends \
    git \
    less \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

RUN git clone --quiet https://github.com/pallets/click /app \
    && git checkout --quiet cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 \
    && rm -rf .git \
    && git init -q \
    && git config user.email "benchmark@example.com" \
    && git config user.name "Benchmark" \
    && git add -A \
    && git commit -q -m "pinned base snapshot"

RUN pip install --no-cache-dir -e . pytest==8.4.1 \
    && useradd -m -u 1000 -s /bin/bash agent \
    && chown -R 1000:1000 /app
