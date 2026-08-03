# Minimal container for the SMART on FHIR reference app.
#   docker build -t hls-smart-app .
#   docker run --rm -p 8000:8000 --env-file .env hls-smart-app
FROM python:3.11-slim

WORKDIR /app
ENV PYTHONUNBUFFERED=1

# Install deps from pyproject (no dev group) using pip for a small, uv-free image.
COPY pyproject.toml ./
RUN pip install --no-cache-dir \
    "fastapi>=0.115" "uvicorn[standard]>=0.30" "httpx>=0.27" "jinja2>=3.1" "itsdangerous>=2.2"

COPY app ./app

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
