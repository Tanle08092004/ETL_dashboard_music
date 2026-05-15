# Music Big Data Platform (Enterprise BI Edition)

He thong Data Engineering thu thap, xu ly va phan tich du lieu am nhac tu MusicBrainz, YouTube va Last.fm. He thong hien da tich hop ca Streamlit va Apache Superset de toi uu hoa viec phan tich.

## Luong du lieu (Data Flow)
1. Extraction: Collector cao du lieu Song-Centric tu 3 nguon API.
2. Transformation: Spark xu ly va phan loai thanh Fact/Dimension trong MinIO.
3. Orchestration: Airflow dieu phoi chay tu dong luc 12:00 hang ngay.
4. Visualization: 
    - Streamlit: Bao cao nhanh, tu dong.
    - Apache Superset: Tu tuy chinh bieu do bang keo tha (Self-service BI).

## Huong dan khoi dong
### 1. Cau hinh
Tao tep .env tai thu muc goc voi cac API Keys:
```text
LASTFM_API_KEY=...
YOUTUBE_API_KEY=...
```

### 2. Chay he thong
```bash
docker compose up -d --build
```

### 3. Cac cong truy cap
- Streamlit Dashboard: http://localhost:8501
- Apache Superset: http://localhost:8088 (User: admin / Pass: admin)
- Airflow: http://localhost:8080
- MinIO: http://localhost:9011

## To chuc du lieu
Du lieu luu tai MinIO bucket music-data:
- raw/dim_artists/: Thong tin nghe si & quoc gia.
- raw/dim_songs/: Danh sach bai hat & link video.
- raw/fact_metrics/: Chi so Views, Reach, Listeners (loai trung hang ngay).

## Tinh nang cao cap
- Hybrid YouTube Tracking: Ket hop kenh chinh thuc va video viral.
- Deduplication: Chi giu lai du lieu moi nhat trong ngay.
- Self-service BI: Tu tao bieu do trong Superset qua ket noi DuckDB.
