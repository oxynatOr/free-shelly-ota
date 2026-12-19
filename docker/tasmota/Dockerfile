# Build image for `build --tasmota --compile`: PlatformIO at a fixed version (the docker-tasmota image ships 6.2.0.post1,
# which Tasmota's current platform refuses). The Tasmota source and PlatformIO's cache live in a Docker volume, not here.
FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir platformio==6.2.0
ENV PLATFORMIO_CORE_DIR=/tasmota/.pio-core
WORKDIR /tasmota
