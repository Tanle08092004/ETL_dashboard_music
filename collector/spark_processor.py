from pyspark.sql import SparkSession
from pyspark.sql import functions as F
import os

# Configuration for S3 (MinIO)
S3_ENDPOINT = os.getenv("S3_ENDPOINT", "http://minio:9000")
S3_ACCESS_KEY = os.getenv("S3_ACCESS_KEY", "admin")
S3_SECRET_KEY = os.getenv("S3_SECRET_KEY", "password123")

spark = SparkSession.builder \
    .appName("MusicStarSchemaAnalyzer") \
    .config("spark.jars.packages", "org.apache.hadoop:hadoop-aws:3.3.4,com.amazonaws:aws-java-sdk-bundle:1.12.262") \
    .config("spark.hadoop.fs.s3a.endpoint", S3_ENDPOINT) \
    .config("spark.hadoop.fs.s3a.access.key", S3_ACCESS_KEY) \
    .config("spark.hadoop.fs.s3a.secret.key", S3_SECRET_KEY) \
    .config("spark.hadoop.fs.s3a.path.style.access", "true") \
    .config("spark.hadoop.fs.s3a.impl", "org.apache.hadoop.fs.s3a.S3AFileSystem") \
    .master("local[*]") \
    .getOrCreate()

try:
    # 1. Load Data
    df_artists = spark.read.parquet("s3a://music-data/raw/dim_artists/")
    df_videos = spark.read.parquet("s3a://music-data/raw/dim_videos/")
    df_metrics = spark.read.parquet("s3a://music-data/raw/fact_metrics/")

    print("\n" + "="*80)
    print("[*] SCHEMA: DIM_ARTISTS")
    df_artists.printSchema()
    
    print("\n" + "="*80)
    print("[*] SCHEMA: DIM_VIDEOS")
    df_videos.printSchema()

    print("\n" + "="*80)
    print("[*] SCHEMA: FACT_METRICS")
    df_metrics.printSchema()

    # 2. Analysis: Top Artists by Global Reach
    print("\n" + "="*80)
    print("[*] TOP ARTISTS BY REACH (Joined Data)")
    print("="*80)
    
    artist_global = df_metrics.filter("metric_type = 'artist_global'")
    
    df_artist_reach = df_artists.join(artist_global, "mbid") \
        .select("name", "genre", "lastfm_listeners", "youtube_channel_views") \
        .orderBy(F.desc("lastfm_listeners"))
    
    df_artist_reach.show(10, truncate=False)

    # 3. Analysis: Top Videos & Engagement
    print("\n" + "="*80)
    print("[*] TOP VIDEOS BY ENGAGEMENT RATE (Likes/Views)")
    print("="*80)
    
    video_metrics = df_metrics.filter("metric_type = 'youtube_video'")
    
    df_video_engagement = df_videos.join(video_metrics, df_videos.video_id == video_metrics.target_id) \
        .withColumn("engagement_rate", (F.col("likes") / F.col("views")) * 100) \
        .select("artist_name", "title", "views", "likes", "engagement_rate") \
        .orderBy(F.desc("engagement_rate"))

    # Since artist_name is not in dim_videos, we need to join with dim_artists first
    df_video_full = df_videos.join(df_artists, "mbid") \
        .join(video_metrics, df_videos.video_id == video_metrics.target_id) \
        .withColumn("engagement_rate", (F.col("likes") / F.col("views")) * 100) \
        .select(df_artists.name.alias("artist"), "title", "views", "likes", "engagement_rate") \
        .orderBy(F.desc("engagement_rate"))

    df_video_full.show(15, truncate=True)

except Exception as e:
    print(f"\n[!] Error: {str(e)}")

spark.stop()
