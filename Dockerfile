FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.lock .
RUN pip install --no-cache-dir -r requirements.lock

COPY backend/ backend/
COPY main.py .

WORKDIR /app/backend
CMD ["uvicorn", "gojo_server:app", "--host", "0.0.0.0", "--port", "8080", "--no-proxy-headers", "--workers", "1"]
