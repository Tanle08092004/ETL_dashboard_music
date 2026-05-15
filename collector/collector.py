import requests
import pandas as pd
import time
import os
import json
import random
import boto3
import io
from botocore.client import Config
from googleapiclient.discovery import build
import re

# Configuration
GENRE = os.getenv("MUSIC_GENRE", "electronic")
USER_AGENT = "MusicBigDataCollector/1.0 ( tanlnt@example.com )"

# S3 Configuration
S3_ENDPOINT = os.getenv("S3_ENDPOINT", "http://minio:9000")
S3_ACCESS_KEY = os.getenv("S3_ACCESS_KEY", "admin")
S3_SECRET_KEY = os.getenv("S3_SECRET_KEY", "password123")
S3_BUCKET = "music-data"

# API Keys
LASTFM_API_KEY = os.getenv("LASTFM_API_KEY")
YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY")

# Initialize YouTube Client
youtube = None
if YOUTUBE_API_KEY and "your_" not in YOUTUBE_API_KEY:
    try:
        youtube = build('youtube', 'v3', developerKey=YOUTUBE_API_KEY)
    except Exception as e:
        print(f"[!] YouTube Init Error: {e}")

# Persistent state
CHECKPOINT_FILE = "/app/data_v2/checkpoint.json"
GENRES = ["electronic", "rock", "jazz", "classical", "pop", "hip hop", "metal", "blues", "country", "reggae", "punk", "folk", "soul", "rnb"]
LIMIT_PER_PAGE = 100

# Initialize S3 Client
s3_client = boto3.client(
    's3',
    endpoint_url=S3_ENDPOINT,
    aws_access_key_id=S3_ACCESS_KEY,
    aws_secret_access_key=S3_SECRET_KEY,
    config=Config(signature_version='s3v4'),
    region_name='us-east-1'
)

def ensure_bucket_exists():
    try:
        s3_client.head_bucket(Bucket=S3_BUCKET)
    except:
        print(f"[*] Creating bucket: {S3_BUCKET}")
        s3_client.create_bucket(Bucket=S3_BUCKET)

def load_existing_mbids():
    try:
        response = s3_client.list_objects_v2(Bucket=S3_BUCKET, Prefix="raw/dim_artists/")
        files = [obj['Key'] for obj in response.get('Contents', []) if obj['Key'].endswith('.parquet')]
        existing_mbids = set()
        for f in files:
            obj = s3_client.get_object(Bucket=S3_BUCKET, Key=f)
            df = pd.read_parquet(io.BytesIO(obj['Body'].read()))
            existing_mbids.update(df['mbid'].tolist())
        return existing_mbids
    except:
        return set()

def load_checkpoint():
    if os.path.exists(CHECKPOINT_FILE):
        try:
            with open(CHECKPOINT_FILE, 'r') as f:
                return json.load(f)
        except:
            pass
    return {"genre_idx": 0, "offset": 0}

def save_checkpoint(genre_idx, offset):
    os.makedirs(os.path.dirname(CHECKPOINT_FILE), exist_ok=True)
    with open(CHECKPOINT_FILE, 'w') as f:
        json.dump({"genre_idx": genre_idx, "offset": offset}, f)

def get_artist_extra_details(mbid):
    try:
        url = f"https://musicbrainz.org/ws/2/artist/{mbid}?inc=url-rels+release-groups&fmt=json"
        res = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=10).json()
        release_count = len(res.get("release-groups", []))
        official_yt_id = None
        for rel in res.get("relations", []):
            url_str = rel.get("url", {}).get("resource", "")
            if "youtube.com" in url_str:
                match = re.search(r"/(channel|user|c)/([^/?#]+)", url_str)
                if match:
                    official_yt_id = match.group(2)
                    break
        return release_count, official_yt_id
    except:
        return 0, None

def get_youtube_song_metrics(artist_name, official_channel_id=None):
    if not youtube:
        return None, 0, []
    
    official_views = None
    search_views = 0
    song_list = []
    
    try:
        # 1. Official Channel Views (Optional)
        if official_channel_id:
            res = youtube.search().list(q=official_channel_id, type='channel', part='id', maxResults=1).execute()
            if res.get('items'):
                cid = res['items'][0]['id']['channelId']
                stat_res = youtube.channels().list(id=cid, part='statistics').execute()
                if stat_res.get('items'):
                    official_views = int(stat_res['items'][0]['statistics'].get('viewCount', 0))

        # 2. Song Search (Top 10 Results = Total Reach)
        search_res = youtube.search().list(
            q=f"{artist_name} official",
            part='snippet',
            order='viewCount',
            maxResults=10,
            type='video'
        ).execute()
        
        video_ids = [v['id']['videoId'] for v in search_res.get('items', [])]
        if video_ids:
            details = youtube.videos().list(id=",".join(video_ids), part='statistics,snippet').execute()
            for v in details.get('items', []):
                v_stats = v.get('statistics', {})
                v_views = int(v_stats.get('viewCount', 0))
                search_views += v_views
                song_list.append({
                    "song_id": v['id'],
                    "title": v['snippet']['title'],
                    "views": v_views,
                    "likes": int(v_stats.get('likeCount', 0)),
                    "comments": int(v_stats.get('commentCount', 0)),
                    "url": f"https://www.youtube.com/watch?v={v['id']}",
                    "published_at": v['snippet']['publishedAt']
                })
                
        return official_views, search_views, song_list
    except:
        return None, 0, []

def get_lastfm_metrics(artist_name):
    if not LASTFM_API_KEY or "your_" in LASTFM_API_KEY: return 0, 0
    try:
        url = "http://ws.audioscrobbler.com/2.0/"
        params = {"method": "artist.getInfo", "artist": artist_name, "api_key": LASTFM_API_KEY, "format": "json"}
        res = requests.get(url, params=params, timeout=5).json()
        stats = res.get("artist", {}).get("stats", {})
        return int(stats.get("listeners", 0)), int(stats.get("playcount", 0))
    except: return 0, 0

def fetch_with_retry(genre, offset, max_retries=5):
    url = "https://musicbrainz.org/ws/2/artist/"
    params = {"query": f"tag:{genre}", "fmt": "json", "limit": LIMIT_PER_PAGE, "offset": offset}
    headers = {"User-Agent": USER_AGENT}
    for attempt in range(max_retries):
        try:
            response = requests.get(url, params=params, headers=headers, timeout=30)
            if response.status_code == 200: return response.json()
            time.sleep(1)
        except: time.sleep(2)
    return None

def upload_to_s3(df, path):
    if df.empty: return
    buffer = io.BytesIO()
    df.to_parquet(buffer, engine="pyarrow", compression="snappy", index=False)
    buffer.seek(0)
    s3_client.upload_fileobj(buffer, S3_BUCKET, path)

def process_and_save(artists, genre, existing_mbids):
    if not artists: return
    timestamp = int(time.time() * 1000)
    batch_time = pd.Timestamp.now()
    
    dim_artists, dim_songs, fact_metrics = [], [], []
    
    print(f"[*] Analyzing {len(artists)} artists by individual songs...")
    
    for artist in artists:
        mbid, name = artist.get("id"), artist.get("name")
        
        # 1. Multi-Source Metrics
        rel_count, official_yt_id = get_artist_extra_details(mbid)
        ls_listeners, ls_playcount = get_lastfm_metrics(name)
        yt_official_views, yt_song_reach, yt_songs = get_youtube_song_metrics(name, official_yt_id)
        
        # 2. Dimensions
        if mbid not in existing_mbids:
            tags_raw = artist.get("tags", [])
            tag_list = [f"{t.get('name')}" for t in sorted(tags_raw, key=lambda x: x.get("count", 0), reverse=True)][:5]
            dim_artists.append({
                "mbid": mbid, "name": name, "type": artist.get("type", "Person"),
                "country": artist.get("country", "??"), "genre": genre,
                "top_tags": ", ".join(tag_list), "release_count": rel_count,
                "official_channel_id": official_yt_id
            })
            for s in yt_songs:
                dim_songs.append({
                    "song_id": s['song_id'], "mbid": mbid, "title": s['title'], 
                    "url": s['url'], "published_at": s['published_at']
                })
        
        # 3. Facts
        # Individual Song Metrics
        for s in yt_songs:
            fact_metrics.append({
                "mbid": mbid, "target_id": s['song_id'], "type": "song_detail",
                "views": s['views'], "likes": s['likes'], "comments": s['comments'], "timestamp": batch_time
            })
        # Artist Global Reach (Sum of songs)
        fact_metrics.append({
            "mbid": mbid, "target_id": mbid, "type": "artist_global",
            "youtube_official_views": yt_official_views, # Can be None/null
            "youtube_song_reach": yt_song_reach, # Sum of top videos
            "listeners": ls_listeners, "playcount": ls_playcount, "timestamp": batch_time
        })
    
    upload_to_s3(pd.DataFrame(dim_artists), f"raw/dim_artists/genre={genre}/batch_{timestamp}.parquet")
    upload_to_s3(pd.DataFrame(dim_songs), f"raw/dim_songs/genre={genre}/batch_{timestamp}.parquet")
    upload_to_s3(pd.DataFrame(fact_metrics), f"raw/fact_metrics/genre={genre}/batch_{timestamp}.parquet")
    print(f"[SUCCESS] Song-centric batch stored. New Songs: {len(dim_songs)}, Fact Records: {len(fact_metrics)}.")

def run_step(existing_mbids):
    state = load_checkpoint()
    g_idx, offset = state["genre_idx"], state["offset"]
    if g_idx >= len(GENRES): return False
    genre = GENRES[g_idx]
    data = fetch_with_retry(genre, offset)
    if not data: return True
    artists = data.get("artists", [])
    if not artists:
        save_checkpoint(g_idx + 1, 0)
        return True
    process_and_save(artists, genre, existing_mbids)
    save_checkpoint(g_idx, offset + LIMIT_PER_PAGE)
    return True

if __name__ == "__main__":
    ensure_bucket_exists()
    cache = load_existing_mbids()
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == '--once':
        run_step(cache)
    else:
        while run_step(cache):
            time.sleep(1.2)
