# версия образа должна совпадать с playwright в requirements.txt
FROM mcr.microsoft.com/playwright/python:v1.66.1-noble
# шрифты для ников на китайском, японском и с эмодзи
RUN apt-get update && apt-get install -y --no-install-recommends fonts-noto-core fonts-noto-cjk fonts-noto-color-emoji && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY recap recap
RUN mkdir /data && chown pwuser /data
ENV DATA_DIR=/data PYTHONUNBUFFERED=1
USER pwuser
CMD ["python", "-m", "recap"]
