# syntax=docker/dockerfile:1
# ---------- Builder ----------
FROM python:3.12-slim AS builder

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libjpeg-dev \
    zlib1g-dev \
    libheif-dev \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /build
COPY app/requirements.txt /build/requirements.txt

RUN pip wheel --no-cache-dir --wheel-dir /build/wheels -r /build/requirements.txt

# ---------- Final ----------
FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    cups-client \
    fonts-dejavu-core \
    libfreetype6 \
    fontconfig \
    libjpeg62-turbo \
    zlib1g \
    libheif1 \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY app/ /app/

# The wheels are bind-mounted from the builder stage rather than COPYed in. A
# COPY commits them to their own layer, and the `rm -rf` that used to follow
# could only write a whiteout on top of that layer -- it cannot remove a layer
# that is already committed, so the wheels shipped in every pull. A bind mount
# is never committed to a layer, so there is nothing left to remove.
RUN --mount=type=bind,from=builder,source=/build/wheels,target=/wheels \
    pip install --no-cache-dir --no-index --find-links=/wheels -r requirements.txt

ENV PYTHONUNBUFFERED=1
ENV PORT=8099
VOLUME ["/data"]
EXPOSE ${PORT}

CMD ["sh", "-c", "python -m uvicorn main:app --host 0.0.0.0 --port ${PORT:-8099} --proxy-headers --forwarded-allow-ips '*'"]
