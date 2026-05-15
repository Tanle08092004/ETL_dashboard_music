import os
import requests
import pandas as pd
import boto3
import io
import time
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed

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

def process_single_artist(a, genre, existing_mbids, rank):
    """Xử lý một nghệ sĩ: lấy MBID, chi tiết, stats và rank"""
    name = a['name']
    mbid = a.get('mbid')
    
    if not mbid:
        details = get_artist_details(name)
        if not details: return None
        mbid = details['mbid']
        country = details.get('country', '??')
    else:
        country = '??'

    dim_data = None
    if mbid not in existing_mbids:
        release_count = get_artist_stats(mbid)
        dim_data = {
            'mbid': mbid, 'name': name, 'country': country, 
            'genre': genre, 'release_count': release_count
        }
    
    stats = get_lastfm_stats(name)
    fact_data = {
        'mbid': mbid, 'timestamp': datetime.now(),
        'listeners': stats['listeners'], 'playcount': stats['playcount'],
        'rank_in_genre': rank,
        'type': 'artist_global', 'target_id': mbid, 'genre': genre
    }
    return dim_data, fact_data

def run_pipeline():
    existing_mbids = load_existing_mbids()
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    
    if MUSIC_GENRES_ENV.lower() == "all":
        genres_to_process = get_top_genres()
    else:
        genres_to_process = MUSIC_GENRES_ENV.split(',')
    
    for genre in genres_to_process:
        print(f"[*] Starting genre: {genre}")
        page = 1
        limit = 1000
        batch_count = 1
        dim_batch = []
        fact_batch = []
        
        while True:
            print(f"  [>] Fetching page {page} for {genre}...")
            url = f"http://ws.audioscrobbler.com/2.0/?method=tag.gettopartists&tag={genre}&api_key={LASTFM_API_KEY}&format=json&limit={limit}&page={page}"
            try:
                res = requests.get(url).json()
                artists = res.get('topartists', {}).get('artist', [])
                if not artists: break
                
                total_pages = int(res.get('topartists', {}).get('@attr', {}).get('totalPages', 1))
                processed_count = 0
                
                # Xử lý 5 luồng để tăng tốc
                with ThreadPoolExecutor(max_workers=5) as executor:
                    futures = [executor.submit(process_single_artist, a, genre, existing_mbids, (page-1)*limit + idx + 1) 
                               for idx, a in enumerate(artists)]
                    
                    for future in as_completed(futures):
                        result = future.result()
                        time.sleep(0.1) 
                        if result:
                            d, f = result
                            if f:
                                if d:
                                    dim_batch.append(d)
                                    existing_mbids.add(d['mbid'])
                                fact_batch.append(f)
                            
                        processed_count += 1
                        
                        if len(dim_batch) >= 100 or len(fact_batch) >= 100:
                            print(f"  [S3] Uploading batch {batch_count} for {genre}...")
                            upload_to_s3(pd.DataFrame(dim_batch), f"raw/dim_artists/genre={genre}/batch_{timestamp}_{batch_count}.parquet")
                            upload_to_s3(pd.DataFrame(fact_batch), f"raw/fact_metrics/genre={genre}/batch_{timestamp}_{batch_count}.parquet")
                            dim_batch = []
                            fact_batch = []
                            batch_count += 1
                        
                        if processed_count % 10 == 0: 
                            print(f"    - Processed {processed_count}/{len(artists)} artists on page {page}...")
                
                if page >= total_pages: break
                page += 1
                time.sleep(0.05)
            except Exception as e:
                print(f"[!] Error at page {page}: {e}")
                break
        
        # Final flush for genre
        if dim_batch or fact_batch:
            upload_to_s3(pd.DataFrame(dim_batch), f"raw/dim_artists/genre={genre}/batch_{timestamp}_final.parquet")
            upload_to_s3(pd.DataFrame(fact_batch), f"raw/fact_metrics/genre={genre}/batch_{timestamp}_final.parquet")

if __name__ == "__main__":
    ensure_bucket_exists()
    run_pipeline()
