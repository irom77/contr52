# Contr52 behind Brill's Seat Robot API, CPU only, with Creole's weights inside.
#   docker build --build-arg BUILD=$(git describe --always --dirty) -t contr52 .
#   docker run --rm -p 8080:8080 contr52
FROM python:3.12-slim AS build
RUN apt-get update && apt-get install -y --no-install-recommends git
COPY --from=ghcr.io/astral-sh/uv:0.11.16 /uv /bin/
ENV UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1
WORKDIR /app
COPY scripts scripts
RUN python scripts/get_models.py
COPY pyproject.toml uv.lock README.md ./
# endplay lists matplotlib for drawing deals; only its solver is used here.
ENV SKIP="--no-install-package matplotlib --no-install-package pillow --no-install-package fonttools \
--no-install-package kiwisolver --no-install-package contourpy --no-install-package cycler"
RUN uv sync --frozen --no-dev --no-install-project $SKIP
COPY LICENSE NOTICE ./
COPY src src
RUN uv sync --frozen --no-dev $SKIP

FROM python:3.12-slim
LABEL org.opencontainers.image.source="https://github.com/irom77/contr52" \
      org.opencontainers.image.description="A bridge robot for the Brill daily events, built on Creole" \
      org.opencontainers.image.licenses="Apache-2.0"
RUN useradd --system --no-create-home contr52
WORKDIR /app
COPY --from=build /app /app
ARG BUILD=unknown
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 CONTR52_BUILD=$BUILD
USER contr52
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/')"]
CMD ["gunicorn", "-w", "1", "--threads", "4", "-t", "300", "--limit-request-line", "8190", "--no-control-socket", \
     "-b", "0.0.0.0:8080", "contr52.server:make_app()"]
