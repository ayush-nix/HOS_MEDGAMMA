FROM python:3.10-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    tesseract-ocr \
    poppler-utils \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements and install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . .

# Create output directory
RUN mkdir -p generated_soc_simple

# Expose port
EXPOSE 8013

# Run the application
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8013", "--reload"]
