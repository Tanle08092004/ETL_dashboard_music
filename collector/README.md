# Collector & ETL Module

This module handles the extraction and transformation logic, ensuring high-quality data is fed into the storage layer.

## 1. collector.py (Data Ingestion)
The collector uses a batch-processing approach to fetch data from multiple APIs.

### Strategies:
- **Resumption Logic**: Uses `checkpoint.json` and existing MBIDs in S3 to avoid redundant API calls.
- **Hybrid YouTube Tracking**:
    1. Fetches official channel views (if linked).
    2. Searches for the Top 10 most relevant videos for each artist's top songs.
    3. Aggregates these into `youtube_song_reach`.

### Usage:
```bash
# Run a manual ingestion batch
python3 collector/collector.py --once
```

## 2. spark_processor.py (Transformation)
Uses Apache Spark to process raw Parquet files from MinIO.

### Key Logic:
- **Deduplication**: Uses Window functions to identify and keep only the latest record for each (Artist/Song, Date) pair.
- **Relational Mapping**: Maps metrics to the correct Dimension tables (`dim_artists`, `dim_songs`).

## 3. Configuration
Ensure the `requirements.txt` is installed or the Docker image is built to include dependencies like `pycountry`, `boto3`, and `duckdb`.
