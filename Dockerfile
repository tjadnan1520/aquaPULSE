FROM python:3.12-slim
WORKDIR /srv
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 AQUA_DB_PATH=/srv/var/aquapulse.db
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY ml ./ml
COPY Data_Pack ./Data_Pack
COPY docs ./docs
RUN useradd --system --uid 10001 aqua && mkdir -p var && chown aqua var
USER aqua
EXPOSE 8000
# Hosting platforms such as Render set PORT; local runs use 8000.
HEALTHCHECK --interval=15s --timeout=3s --start-period=20s CMD python -c "import os,urllib.request;urllib.request.urlopen('http://localhost:'+os.getenv('PORT','8000')+'/health')"
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
