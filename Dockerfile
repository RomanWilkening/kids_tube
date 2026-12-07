FROM node:24-trixie-slim AS javascript

FROM python:3.13-slim-trixie

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 DATA_DIR=/data
WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10001 kidstube \
    && useradd --uid 10001 --gid 10001 --no-create-home kidstube \
    && install -d -o kidstube -g kidstube /data

COPY --from=javascript /usr/local/bin/node /usr/local/bin/node
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py .
COPY templates/ templates/
COPY static/ static/

USER 10001:10001
EXPOSE 3000
HEALTHCHECK --interval=30s --timeout=3s CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:3000/healthz', timeout=2).close()"]
CMD ["gunicorn", "--bind", "0.0.0.0:3000", "--no-control-socket", "--workers", "1", "--threads", "4", "app:app"]
