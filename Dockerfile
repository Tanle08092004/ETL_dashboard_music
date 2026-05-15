FROM python:3.9-slim

WORKDIR /app

# Install Java and procps (required for Spark)
RUN apt-get update && apt-get install -y default-jre procps && \
    apt-get clean && rm -rf /var/lib/apt/lists/*

# Set JAVA_HOME
ENV JAVA_HOME=/usr/lib/jvm/default-java

# Install dependencies
COPY collector/requirements.txt .
RUN pip install --no-cache-dir --default-timeout=100 -r requirements.txt

# Copy directories
COPY collector/ ./collector/

# Create data directory
RUN mkdir -p /app/data_v2

# Default command (can be overridden)
CMD ["python", "-u", "collector/collector.py"]
