FROM python:3.11-slim

# Install system dependencies (ffmpeg, OpenCV needs)
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        ffmpeg \
        libgl1-mesa-glx \
        libglib2.0-0 \
        libsm6 \
        libxext6 \
        libxrender1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install CPU-only PyTorch first (much smaller than GPU version)
RUN pip install --no-cache-dir torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cpu

# Install remaining dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy app code
COPY app.py pipeline.py vision.py utils.py ./
COPY templates/ templates/
COPY static/ static/

# Create output directory
RUN mkdir -p output

# Port is set by Railway/Render via PORT env var
ENV PORT=8080
EXPOSE 8080

CMD ["python", "app.py"]
