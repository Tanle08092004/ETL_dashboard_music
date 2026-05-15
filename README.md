# Music Intelligence & Big Data Platform (Minimalist Version)

![Architecture Diagram](./docs/architecture_no_yt.png)

An end-to-end automated data engineering pipeline for music analytics. This platform focuses on high-quality metadata from **MusicBrainz** and listening statistics from **Last.fm**.

## 1. System Architecture

```mermaid
graph LR
    subgraph "Step 1: Data Sources"
        MB[MusicBrainz API]
        LF[Last.fm API]
    end

    subgraph "Step 2: Ingestion"
        AF[Airflow] -->|1. Trigger| CO[Collector]
        CO -->|2. Store Parquet| MN[(MinIO Data Lake)]
    end

    subgraph "Step 3: Processing"
        AF -->|3. Trigger| SP[Spark]
        MN -->|4. Clean/Dedup| SP
        SP -->|5. Update| MN
    end

    subgraph "Step 4: BI & Analytics"
        MN -->|6. SQL via DuckDB| ST[Streamlit]
        MN -->|7. SQL via DuckDB| AS[Superset]
    end
```

## 2. Data Strategy
The platform follows a **Metadata-First** approach:
- **Core Metadata**: Fetches artist origin, genre, and release productivity from MusicBrainz.
- **Engagement Metrics**: Tracks real-time listener counts and total playcounts from Last.fm.

## 3. Data Schema (Star Schema)
- **dim_artists**: MBID, Name, Country (ISO mapped), Genre, Release Count.
- **fact_metrics**: Time-series listeners and playcounts. Deduplicated daily.

## 4. Storage & Database Infrastructure
- **Primary Storage**: **MinIO (S3-Compatible)**. Data stored in `music-data` bucket.
- **Storage Format**: **Apache Parquet**.
- **Analytical Engine**: **DuckDB**.
- **Internal Metadata**: **SQLite** (for Airflow/Superset).

## 5. Getting Started

### Prerequisites
- Docker & Docker Compose
- API Key for Last.fm

### Configuration
Create a `.env` file:
```text
LASTFM_API_KEY=your_key_here
MUSIC_GENRE=electronic
```

### Deployment
```bash
docker compose up -d --build
```

### Access Ports
- **Streamlit Dashboard**: [http://localhost:8501](http://localhost:8501)
- **Apache Superset (BI)**: [http://localhost:8088](http://localhost:8088) (Login: admin/admin)
- **Airflow**: [http://localhost:8080](http://localhost:8080)
- **MinIO Console**: [http://localhost:9011](http://localhost:9011)
