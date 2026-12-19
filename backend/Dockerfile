# Overhead API image (also used locally via docker-compose).
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Dependencies first so code changes don't reinstall them.
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY overhead ./overhead

RUN useradd --create-home --uid 10001 app
USER app

EXPOSE 8000
# Render sets $PORT; default to 8000 elsewhere. One worker fits the 512 MB free tier.
CMD ["sh", "-c", "exec uvicorn overhead.api.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
