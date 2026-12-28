FROM python:3.11-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV PORT=8080
EXPOSE 8080
CMD ["python", "bot.py"]
ENV BRAIN_URL=https://raw.githubusercontent.com/morning1079mor-arch/mafa-bot-Dita-/main/brain.json
