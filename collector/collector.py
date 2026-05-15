import os
import requests
import pandas as pd
import boto3
import io
import time
from datetime import datetime

# --- Configuration ---
LASTFM_API_KEY = os.getenv("LASTFM_API_KEY")
MUSIC_GENRE = os.getenv("MUSIC_GENRE", "electronic")
S3_ENDPOINT = os.getenv("S3_ENDPOINT", "http://minio:9000")
S3_ACCESS_KEY = os.getenv("S3_ACCESS_KEY", "admin")
S3_SECRET_KEY = os.getenv("S3_SECRET_KEY", "password123")
S3_BUCKET = "music-data"

# Initialize S3 Client
s3 = boto3.client(
    's3',
    endpoint_url=S3_ENDPOINT,
    aws_access_key_id=S3_ACCESS_KEY,
    aws_secret_access_key=S3_SECRET_KEY,
    region_name='us-east-1'
)

def ensure_bucket_exists():
    try:
        s3.create_bucket(Bucket=S3_BUCKET)
        print(f"[*] Created bucket: {S3_BUCKET}")
    except s3.exceptions.BucketAlreadyOwnedByYou:
        pass

def get_lastfm_artists(genre, limit=100):
    url = f"http://ws.audioscrobbler.com/2.0/?method=tag.gettopartists&tag={genre}&api_key={LASTFM_API_KEY}&format=json&limit={limit}"
    res = requests.get(url).json()
    return res.get('topartists', {}).get('artist', [])

def get_artist_details(artist_name):
    """Fetch details from MusicBrainz"""
    try:
        url = f"https://musicbrainz.org/ws/2/artist/?query=artist:{artist_name}&fmt=json"
        res = requests.get(url, headers={'User-Agent': 'MusicDataCollector/1.0'}).json()
        if res['artists']:
            a = res['artists'][0]
            return {
                'mbid': a['id'],
                'country': a.get('country', '??'),
                'name': a['name']
            }
    except: pass
    return None

def get_artist_stats(mbid):
    """Fetch releases count from MusicBrainz"""
    try:
        url = f"https://musicbrainz.org/ws/2/artist/{mbid}?inc=release-groups&fmt=json"
        res = requests.get(url, headers={'User-Agent': 'MusicDataCollector/1.0'}).json()
        return len(res.get('release-groups', []))
    except: return 0

def get_lastfm_stats(artist_name):
    """Fetch listeners/playcount from Last.fm"""
    try:
        url = f"http://ws.audioscrobbler.com/2.0/?method=artist.getinfo&artist={artist_name}&api_key={LASTFM_API_KEY}&format=json"
        res = requests.get(url).json()
        return {
            'listeners': int(res['artist']['stats']['listeners']),
            'playcount': int(res['artist']['stats']['playcount'])
        }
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

def run_step(existing_mbids):
    print(f"[*] Analyzing {MUSIC_GENRE} artists...")
    top_artists = get_lastfm_artists(MUSIC_GENRE)
    
    dim_artists = []
    fact_metrics = []
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    
    for a in top_artists:
        name = a['name']
        details = get_artist_details(name)
        if not details: continue
        
        mbid = details['mbid']
        # Dim Artists (only new ones)
        if mbid not in existing_mbids:
            release_count = get_artist_stats(mbid)
            dim_artists.append({
                'mbid': mbid,
                'name': details['name'],
                'country': details['country'],
                'genre': MUSIC_GENRE,
                'release_count': release_count
            })
            existing_mbids.add(mbid)
        
        # Fact Metrics (always collect)
        stats = get_lastfm_stats(name)
        fact_metrics.append({
            'mbid': mbid,
            'timestamp': datetime.now(),
            'listeners': stats['listeners'],
            'playcount': stats['playcount'],
            'type': 'artist_global',
            'target_id': mbid
        })
        time.sleep(0.5) # Rate limit

    # Upload to S3
    upload_to_s3(pd.DataFrame(dim_artists), f"raw/dim_artists/genre={MUSIC_GENRE}/batch_{timestamp}.parquet")
    upload_to_s3(pd.DataFrame(fact_metrics), f"raw/fact_metrics/genre={MUSIC_GENRE}/batch_{timestamp}.parquet")
    print(f"[SUCCESS] Collected {len(fact_metrics)} artists.")

if __name__ == "__main__":
    ensure_bucket_exists()
    cache = load_existing_mbids()
    run_step(cache)
