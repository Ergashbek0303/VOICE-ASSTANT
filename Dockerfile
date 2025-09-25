FROM python:3.10-slim

# Set working directory
WORKDIR /app/app

RUN apt-get update && apt-get install -y \
    gcc \
    portaudio19-dev \
    python3-dev \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements if exists, otherwise install dependencies directly
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Copy the rest of the application code
COPY . .

# Expose the port FastAPI will run on
EXPOSE 8000

# Run the FastAPI Socket.IO server
CMD ["python", "app/main.py"]
