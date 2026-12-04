FROM python:3.11.14-slim-bookworm@sha256:65a93d69fa75478d554f4ad27c85c1e69fa184956261b4301ebaf6dbb0a3543d
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
COPY requirements-core.lock requirements.lock pyproject.toml ./
ARG INCLUDE_TOOLS=0
RUN if [ "$INCLUDE_TOOLS" = "1" ]; then LOCK=requirements.lock; else LOCK=requirements-core.lock; fi \
    && python -m pip install --no-cache-dir --require-hashes -r "$LOCK"
COPY . .
RUN python -m pip install --no-deps --no-build-isolation . && python -m pip check \
    && useradd --create-home --uid 10001 quantshield && chown -R quantshield:quantshield /app
USER quantshield
CMD ["python", "-m", "quantshield", "sample"]
