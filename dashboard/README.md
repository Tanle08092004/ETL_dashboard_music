# Data Visualization & BI Hub

The platform provides a dual-dashboard interface to cater to different user needs.

## 1. Streamlit Dashboard (Automated Insights)
- **URL**: http://localhost:8501
- **Focus**: Pre-defined, beautiful visualizations for quick status checks.
- **Features**: 
    - Global Heatmap (ISO-to-Full Name mapping).
    - Artist Performance Radar.
    - Song Engagement Treemap.
    - Data Export (CSV) for external tools.

## 2. Apache Superset (Self-Service BI)
- **URL**: http://localhost:8088
- **Credentials**: `admin` / `admin`
- **Focus**: Advanced custom analytics and data exploration.
- **Workflow**:
    1. Connect to the **DuckDB** engine.
    2. Point to the Parquet files in MinIO.
    3. Drag and drop dimensions/metrics to build your own charts without code.

## 3. Tech Stack
- **Plotly**: For interactive, animated charts.
- **Pycountry**: For standardized geographic mapping.
- **DuckDB**: For high-performance SQL queries on flat files.
