# Slim image, no browser dependency needed (renderer is Pillow-only).
FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# logs/ and output/ are written at runtime; make sure they exist and are writable
RUN mkdir -p logs output

# Runs as non-root for basic container hygiene.
RUN useradd -m botuser && chown -R botuser:botuser /app
USER botuser

CMD ["python3", "bot/bot.py"]
