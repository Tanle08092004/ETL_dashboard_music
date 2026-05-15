import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import boto3
import os
import io
import pycountry
from datetime import datetime

# Page Config
st.set_page_config(page_title="Music Data Intelligence Platform", layout="wide")

# --- UI Aesthetics (Minimalist) ---
st.markdown("""
    <style>
    .main {
        background-color: #0e1117;
    }
    .stMetric {
        background-color: #1e2130;
        padding: 15px;
        border-radius: 5px;
        border-left: 3px solid #4a4a4a;
    }
    </style>
    """, unsafe_allow_html=True)

# Configuration
S3_ENDPOINT = os.getenv("S3_ENDPOINT", "http://minio:9000")
S3_ACCESS_KEY = os.getenv("S3_ACCESS_KEY", "admin")
S3_SECRET_KEY = os.getenv("S3_SECRET_KEY", "password123")
S3_BUCKET = "music-data"

def get_country_name(code):
    if not code or code == '??':
        return 'Other'
    try:
        return pycountry.countries.get(alpha_2=code.upper()).name
    except:
        return code

@st.cache_resource
def get_s3_client():
    return boto3.client(
        's3',
        endpoint_url=S3_ENDPOINT,
        aws_access_key_id=S3_ACCESS_KEY,
        aws_secret_access_key=S3_SECRET_KEY,
        region_name='us-east-1'
    )

@st.cache_data(ttl=600)
def load_and_preprocess_data():
    s3 = get_s3_client()
    def fetch_prefix(prefix):
        try:
            res = s3.list_objects_v2(Bucket=S3_BUCKET, Prefix=prefix)
            files = [obj['Key'] for obj in res.get('Contents', []) if obj['Key'].endswith('.parquet')]
            dfs = [pd.read_parquet(io.BytesIO(s3.get_object(Bucket=S3_BUCKET, Key=f)['Body'].read())) for f in files]
            return pd.concat(dfs, ignore_index=True) if dfs else pd.DataFrame()
        except: return pd.DataFrame()

    artists = fetch_prefix("raw/dim_artists/")
    songs = fetch_prefix("raw/dim_songs/")
    metrics = fetch_prefix("raw/fact_metrics/")
    
    if artists.empty or metrics.empty: return None, None, None

    # Automated Country Mapping
    artists['country_name'] = artists['country'].apply(get_country_name)
    
    metrics['timestamp'] = pd.to_datetime(metrics['timestamp'])
    metrics['date'] = metrics['timestamp'].dt.date
    metrics = metrics.sort_values('timestamp', ascending=False).drop_duplicates(subset=['mbid', 'target_id', 'date'])
    return artists, songs, metrics

artists, songs, metrics = load_and_preprocess_data()

if artists is None:
    st.title("Music Intelligence Platform")
    st.warning("No data found. Please run the Airflow pipeline.")
    st.stop()

artist_metrics = metrics[metrics['type'] == 'artist_global']
song_metrics = metrics[metrics['type'] == 'song_detail']
latest_metrics = artist_metrics.sort_values('timestamp', ascending=False).drop_duplicates(subset=['mbid'])
df_full = pd.merge(artists, latest_metrics, on="mbid")

# Sidebar
st.sidebar.title("Navigation")
selected_genre = st.sidebar.multiselect("Genres", sorted(df_full['genre'].unique()), default=df_full['genre'].unique())
df_filtered = df_full[df_full['genre'].isin(selected_genre)]

# --- Main Layout ---
tab1, tab2, tab3, tab4 = st.tabs(["Global Intelligence", "Artist Portfolio", "Growth Dynamics", "Data Export"])

with tab1:
    st.header("Global Market Reach")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Artists Count", f"{len(df_filtered):,}")
    c2.metric("Total Song Reach", f"{df_filtered['youtube_song_reach'].sum():,.0f}")
    c3.metric("Last.fm Listeners", f"{df_filtered['listeners'].sum():,.0f}")
    c4.metric("Avg Releases", f"{df_filtered['release_count'].mean():,.1f}")

    df_map = df_filtered.groupby('country_name')['youtube_song_reach'].sum().reset_index()
    fig_map = px.choropleth(df_map, locations="country_name", locationmode='country names',
                            color="youtube_song_reach", color_continuous_scale="Viridis",
                            template="plotly_dark", height=600)
    st.plotly_chart(fig_map, use_container_width=True)

with tab2:
    st.header("Artist Profile Analysis")
    col_left, col_right = st.columns([1, 2])
    with col_left:
        selected_artist = st.selectbox("Select Artist", sorted(df_filtered['name'].unique()))
        art_info = df_filtered[df_filtered['name'] == selected_artist].iloc[0]
        st.write(f"**Genre:** {art_info['genre']}")
        st.write(f"**Country:** {art_info['country_name']}")
        st.write(f"**Releases:** {art_info['release_count']}")
    with col_right:
        metrics_list = ['youtube_song_reach', 'listeners', 'playcount']
        fig_radar = go.Figure()
        fig_radar.add_trace(go.Scatterpolar(
            r=[art_info[m] for m in metrics_list], theta=metrics_list, fill='toself', name=selected_artist
        ))
        fig_radar.update_layout(template="plotly_dark")
        st.plotly_chart(fig_radar, use_container_width=True)

with tab3:
    st.header("Growth and Market Trends")
    df_time = df_filtered.groupby([df_filtered['timestamp'].dt.floor('D'), 'genre'])['youtube_song_reach'].sum().reset_index()
    fig_time = px.line(df_time, x='timestamp', y='youtube_song_reach', color='genre', template="plotly_dark")
    fig_time.update_xaxes(rangeslider_visible=True)
    st.plotly_chart(fig_time, use_container_width=True)

with tab4:
    st.header("Data Export Center")
    st.write("Export clean datasets for external BI tools (PowerBI, Tableau, Excel).")
    st.download_button("Download Artist Data (CSV)", df_full.to_csv(index=False), "artists.csv", "text/csv")
    st.download_button("Download Metrics History (CSV)", metrics.to_csv(index=False), "metrics.csv", "text/csv")
