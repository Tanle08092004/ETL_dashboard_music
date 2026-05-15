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
        AS -->|8. Cloud Sync| MD[MotherDuck]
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
- **Analytical Engine**: **DuckDB** & **MotherDuck** (Cloud Hybrid).
- **Internal Metadata**: **SQLite** (for Airflow/Superset).

## 5. Getting Started

### Prerequisites
- Docker & Docker Compose
- API Key for Last.fm
- (Optional) MotherDuck Token for cloud analytics

### Configuration
Create a `.env` file:
```text
LASTFM_API_KEY=your_key_here
MUSIC_GENRES=electronic,pop,rock,hip-hop,jazz
MOTHERDUCK_TOKEN=your_motherduck_token_here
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

## 6. Connecting DuckDB/MotherDuck to Superset
If you forget how to link the data, follow these steps:

### Local DuckDB (Querying MinIO)
1.  **Add Database**: Settings -> Databases -> + Database -> Select **Other**.
2.  **Configuration**:
    - **Engine**: `duckdb`
    - **SQLAlchemy URI**: `duckdb:///:memory:`
3.  **Initialize S3 Access (SQL Lab)**:
    Run this once in Superset's SQL Editor to query MinIO Parquet files:
    ```sql
    INSTALL httpfs;
    LOAD httpfs;
    SET s3_endpoint='minio:9000';
    SET s3_access_key_id='admin';
    SET s3_secret_access_key='password123';
    SET s3_use_ssl=false;
    SET s3_url_style='path';

    -- Example query
    SELECT * FROM read_parquet('s3://music-data/raw/dim_artists/*/*.parquet');
    ```

### MotherDuck (Cloud Analytics)
1.  **Add Database**: Settings -> Databases -> + Database -> Select **MotherDuck**.
2.  **Configuration**:
    - **Database Name**: `my_db` (or your preferred name).
    - **Access Token**: Paste your token from MotherDuck.
    - **Display Name**: `MotherDuck`.
3.  **Alternative (SQLAlchemy URI)**:
    If the native connector is not available, select **Other** and use:
    `duckdb:///md:my_db?motherduck_token=YOUR_TOKEN_HERE`
4.  **Benefits**:
    - Persistence across container restarts.
    - Share datasets with other MotherDuck users.
    - Zero-infrastructure scaling for heavy analytical queries.
