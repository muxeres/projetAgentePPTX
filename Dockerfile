# FROM python:3.13-slim

# ENV PYTHONDONTWRITEBYTECODE=1 \
#     PYTHONUNBUFFERED=1 \
#     NLTK_DATA=/usr/local/share/nltk_data

# WORKDIR /app

# RUN apt-get update && apt-get install -y --no-install-recommends \
#     build-essential \
#     && rm -rf /var/lib/apt/lists/*

# COPY requirements.txt .
# RUN pip install --no-cache-dir -r requirements.txt \
#     && python -m nltk.downloader -d /usr/local/share/nltk_data punkt punkt_tab stopwords

# COPY . .

# RUN mkdir -p outputs logs chroma_db

# EXPOSE 8000

# CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
