# One image for every backend service; SERVICE_MODULE picks which app runs.
FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY bank ./bank
COPY sql ./sql
RUN useradd --uid 10001 --no-create-home app
USER 10001
EXPOSE 8000
ENV SERVICE_MODULE=bank.services.accounts:app
CMD ["sh", "-c", "exec uvicorn ${SERVICE_MODULE} --host 0.0.0.0 --port 8000 --proxy-headers --no-access-log"]
