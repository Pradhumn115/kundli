# kundli web app: FastAPI + PyJHora engine + headless Chromium for PDFs
FROM python:3.11-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends chromium fonts-noto-core fonts-dejavu-core \
 && rm -rf /var/lib/apt/lists/*

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 KUNDLI_IN_CONTAINER=1 PORT=8000
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY kundli ./kundli
COPY web ./web
COPY kundli_cli.py README.md ./
# build the offline place index once, at image build time (~4 s)
RUN python -c "import contextlib,io; f=io.StringIO(); c=contextlib.redirect_stdout(f); c.__enter__(); from kundli import places; places.build_index()"

RUN useradd --create-home app && chown -R app /app
USER app
EXPOSE 8000
CMD ["sh", "-c", "uvicorn web.app:app --host 0.0.0.0 --port ${PORT} --workers ${WEB_WORKERS:-1}"]
