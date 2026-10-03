# Image for the saleha-fix runner: Saleha itself, installed from its own repo,
# plus git and pytest (fix_repo commits the input and runs its tests), on the
# same pinned Python base as the other runners. The runner script is not baked
# in: like every runner it is mounted read-only from sandbox/runners.
#
# Build (the Saleha repo is the named context "saleha"):
#   docker build -t saleha-fix:local \
#     --build-context saleha=C:/Users/alama/saleha-0.1 \
#     -f apps/web/sandbox/images/saleha-fix.Dockerfile apps/web/sandbox
FROM python:3.14-slim@sha256:caaf356f40667c496d405780745b9ac25771c189a51dfcc42430d531ea09f8a2

RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

COPY --from=saleha pyproject.toml README.md /src/saleha/
COPY --from=saleha saleha /src/saleha/saleha
RUN pip install --no-cache-dir /src/saleha pytest \
    && rm -rf /src/saleha

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
