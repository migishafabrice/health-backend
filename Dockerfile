# Backend image, including the diacare_ml package. Build from this folder:
#   docker build -t diacare-backend .
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    ENVIRONMENT=staging

WORKDIR /srv/health-backend

COPY requirements.txt constraints.txt ./
RUN pip install --no-cache-dir -r requirements.txt -c constraints.txt

COPY diacare_ml ./diacare_ml
COPY app ./app

RUN useradd --system --no-create-home diacare
USER diacare

EXPOSE 8000
# Secrets come from the host's environment, never from the image.
# Behind a hosting proxy, also set CLIENT_IP_HEADER or FORWARDED_ALLOW_IPS (see .env.example).
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers"]
