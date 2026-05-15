import os
import requests
import pandas as pd
import boto3
import io
import time
from datetime import datetime

# --- Configuration ---
LASTFM_API_KEY = os.getenv("LASTFM_API_KEY")
MUSIC_GENRES_ENV = os.getenv("MUSIC_GENRES", "electronic,pop,rock,hip-hop,jazz")
S3_ENDPOINT = os.getenv("S3_ENDPOINT", "http://minio:9000")
S3_ACCESS_KEY = os.getenv("S3_ACCESS_KEY", "admin")
S3_SECRET_KEY = os.getenv("S3_SECRET_KEY", "password123")
S3_BUCKET = "music-data"

s3 = boto3.client(
    's3',
    endpoint_url=S3_ENDPOINT,
    aws_access_key_id=S3_ACCESS_KEY,
    aws_secret_access_key=S3_SECRET_KEY,
    region_name='us-east-1'
)

def ensure_bucket_exists():
    try: s3.create_bucket(Bucket=S3_BUCKET)
    except: pass

def get_all_lastfm_artists(genre):
    """Fetch ALL artists for a genre with pagination"""
    all_artists = []
    page = 1
    limit = 1000 
    
    print(f"[*] Fetching ALL artists for genre: {genre}")
    while True:
        url = f"http://ws.audioscrobbler.com/2.0/?method=tag.gettopartists&tag={genre}&api_key={LASTFM_API_KEY}&format=json&limit={limit}&page={page}"
        try:
            res = requests.get(url).json()
            artists = res.get('topartists', {}).get('artist', [])
            if not artists: break
            
            all_artists.extend(artists)
            total_pages = int(res.get('topartists', {}).get('@attr', {}).get('totalPages', 1))
            
            if page >= total_pages: break 
            page += 1
            time.sleep(0.1) # Tốc độ bàn thờ (Max speed)
        except: break
            
    return all_artists

def get_top_genres():
    """Tự động lấy Top 50 tags (thể loại) phổ biến nhất từ Last.fm"""
    print("[*] Automatically fetching top 50 genres from Last.fm...")
    url = f"http://ws.audioscrobbler.com/2.0/?method=tag.gettoptags&api_key={LASTFM_API_KEY}&format=json"
    try:
        res = requests.get(url).json()
        tags = res.get('toptags', {}).get('tag', [])
        return [t['name'] for t in tags[:50]]
    except:
        return ["electronic", "pop", "rock", "hip-hop", "jazz"]

def get_artist_details(artist_name):
    try:
        url = f"https://musicbrainz.org/ws/2/artist/?query=artist:{artist_name}&fmt=json"
        res = requests.get(url, headers={'User-Agent': 'MusicDataCollector/2.0'}).json()
        if res.get('artists'):
            a = res['artists'][0]
            return {'mbid': a['id'], 'country': a.get('country', '??'), 'name': a['name']}
    except: pass
    return None

def get_artist_stats(mbid):
    try:
        url = f"https://musicbrainz.org/ws/2/artist/{mbid}?inc=release-groups&fmt=json"
        res = requests.get(url, headers={'User-Agent': 'MusicDataCollector/2.0'}).json()
        return len(res.get('release-groups', []))
    except: return 0

def get_lastfm_stats(artist_name):
    try:
        url = f"http://ws.audioscrobbler.com/2.0/?method=artist.getinfo&artist={artist_name}&api_key={LASTFM_API_KEY}&format=json"
        res = requests.get(url).json()
        stats = res['artist']['stats']
        return {'listeners': int(stats['listeners']), 'playcount': int(stats['playcount'])}
    except: return {'listeners': 0, 'playcount': 0}

def upload_to_s3(df, path):
    if df.empty: return
    buffer = io.BytesIO()
    df.to_parquet(buffer, index=False)
    buffer.seek(0)
    s3.put_object(Bucket=S3_BUCKET, Key=path, Body=buffer.getvalue())

def load_existing_mbids():
    try:
        response = s3.list_objects_v2(Bucket=S3_BUCKET, Prefix="raw/dim_artists/")
        files = [obj['Key'] for obj in response.get('Contents', []) if obj['Key'].endswith('.parquet')]
        mbids = set()
        for f in files:
            obj = s3.get_object(Bucket=S3_BUCKET, Key=f)
            df = pd.read_parquet(io.BytesIO(obj['Body'].read()))
            mbids.update(df['mbid'].tolist())
        return mbids
    except: return set()

def run_pipeline():
    existing_mbids = load_existing_mbids()
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    
    # Xác định danh sách thể loại cần cào
    if MUSIC_GENRES_ENV.lower() == "all":
        genres_to_process = get_top_genres()
    else:
        genres_to_process = MUSIC_GENRES_ENV.split(',')
    
    for genre in genres_to_process:
        all_artists = get_all_lastfm_artists(genre)
        dim_batch = []
        fact_batch = []
        batch_count = 1
        
        print(f"[*] Processing {len(all_artists)} artists for {genre}...")
        for i, a in enumerate(all_artists):
            name = a['name']
            details = get_artist_details(name)
            if not details: continue
            
            mbid = details['mbid']
            if mbid not in existing_mbids:
                release_count = get_artist_stats(mbid)
                dim_batch.append({
                    'mbid': mbid, 'name': details['name'], 
                    'country': details['country'], 'genre': genre, 
                    'release_count': release_count
                })
                existing_mbids.add(mbid)
            
            stats = get_lastfm_stats(name)
            fact_batch.append({
                'mbid': mbid, 'timestamp': datetime.now(),
                'listeners': stats['listeners'], 'playcount': stats['playcount'],
                'type': 'artist_global', 'target_id': mbid, 'genre': genre
            })
            
            # Flush every 100 artists per genre
            if len(dim_batch) >= 100 or len(fact_batch) >= 100:
                upload_to_s3(pd.DataFrame(dim_batch), f"raw/dim_artists/genre={genre}/batch_{timestamp}_{batch_count}.parquet")
                upload_to_s3(pd.DataFrame(fact_batch), f"raw/fact_metrics/genre={genre}/batch_{timestamp}_{batch_count}.parquet")
                dim_batch = []
                fact_batch = []
                batch_count += 1
            
            if i % 20 == 0: print(f"    - Processed {i}/{len(all_artists)} artists for {genre}...")
            time.sleep(0.1) # Chạy tẹt ga theo yêu cầu

        # Final flush for genre
        if dim_batch or fact_batch:
            upload_to_s3(pd.DataFrame(dim_batch), f"raw/dim_artists/genre={genre}/batch_{timestamp}_final.parquet")
            upload_to_s3(pd.DataFrame(fact_batch), f"raw/fact_metrics/genre={genre}/batch_{timestamp}_final.parquet")

if __name__ == "__main__":
    ensure_bucket_exists()
    run_pipeline()
