
FROM python:3.13-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    NLTK_DATA=/usr/local/share/nltk_data

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt \
    && pip check

RUN python -m nltk.downloader -d /usr/local/share/nltk_data punkt_tab stopwords

COPY src/ ./src/
COPY api/ ./api/
COPY data/dataset_intenciones.csv ./data/dataset_intenciones.csv

RUN mkdir -p chroma_db logs outputs

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=60s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/salud', timeout=4)" || exit 1

CMD ["python", "-m", "uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
RUN python -m nltk.downloader -d /usr/local/share/nltk_data punkt punkt_tab stopwords