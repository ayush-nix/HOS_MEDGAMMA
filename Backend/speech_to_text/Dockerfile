FROM python:3.10-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Install system deps
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    libsndfile1 \
    git \
    build-essential \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements early to leverage Docker cache
COPY requirements.txt .

# Upgrade pip + install torch first (with retries + timeout)
RUN pip install --upgrade pip \
 && pip install --default-timeout=100 --retries=10 torch --index-url https://download.pytorch.org/whl/cpu \
 && pip install --no-cache-dir --default-timeout=100 --retries=10 -r requirements.txt

# Copy rest of app
COPY . .

# Expose FastAPI port
EXPOSE 8002

# Run app
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8002", "--reload"]
