# 🛠 Collector & Processor Module

Module này chịu trách nhiệm thu thập dữ liệu thô từ nhiều nguồn và xử lý chúng thành mô hình dữ liệu chuẩn, tập trung vào **Bài hát (Songs)** làm đơn vị phân tích gốc.

## 1. `collector.py` (Song-Centric Crawler)
Script này thực hiện thu thập dữ liệu từ 3 nguồn chính với chiến lược "Hybrid":
- **MusicBrainz**: Lấy thông tin nghệ sĩ và danh sách các tác phẩm (`release_count`). Đặc biệt, script sẽ soi link YouTube chính chủ từ đây.
- **YouTube (Hybrid Strategy)**: 
    - Nếu có kênh chính chủ: Lấy số liệu `official_channel_views`.
    - Tìm kiếm Top 10 video phổ biến nhất theo tên bài hát/nghệ sĩ: Tổng hợp thành `youtube_song_reach`. Cách này bắt được cả các video clone, lyric, và label uploads.
- **Last.fm**: Lấy số lượng người nghe (`listeners`) và lượt phát nhạc (`playcount`).

**Tính năng đặc biệt:**
- **Resume Logic**: Kiểm tra MBID trong MinIO để tránh cào lại Dimension cũ.
- **Deduplication**: Tự động lấy bản ghi mới nhất trong ngày nếu cào nhiều lần.

## 2. `spark_processor.py` (The Data Engine)
Sử dụng Apache Spark để xử lý dữ liệu Parquet:
- **Star Schema**: Phân tách thành `dim_artists`, `dim_songs` và `fact_metrics`.
- **Deduplication**: Sử dụng Window Function để lọc dữ liệu theo ngày.

## Cách chạy thủ công:
```bash
# Cào dữ liệu một đợt
python collector/collector.py --once

# Chạy Spark phân tích
python collector/spark_processor.py
```
