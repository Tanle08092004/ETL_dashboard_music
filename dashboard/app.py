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
st.set_page_config(page_title="Music Intelligence Hub", layout="wide")

# --- UI Aesthetics ---
st.markdown("""
    <style>
    .main { background-color: #0e1117; }
    .stMetric {
        background-color: #1e2130;
        padding: 15px;
        border-radius: 5px;
        border-left: 3px solid #4a4a4a;
    }
    </style>
    """, unsafe_allow_html=True)

S3_ENDPOINT = os.getenv("S3_ENDPOINT", "http://minio:9000")
S3_ACCESS_KEY = os.getenv("S3_ACCESS_KEY", "admin")
S3_SECRET_KEY = os.getenv("S3_SECRET_KEY", "password123")
S3_BUCKET = "music-data"

def get_country_name(code):
    if not code or code == '??': return 'Other'
    try: return pycountry.countries.get(alpha_2=code.upper()).name
    except: return code

@st.cache_resource
def get_s3_client():
    return boto3.client('s3', endpoint_url=S3_ENDPOINT, aws_access_key_id=S3_ACCESS_KEY,
                        aws_secret_access_key=S3_SECRET_KEY, region_name='us-east-1')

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
    metrics = fetch_prefix("raw/fact_metrics/")
    
    if artists.empty or metrics.empty: return None, None

    artists['country_name'] = artists['country'].apply(get_country_name)
    metrics['timestamp'] = pd.to_datetime(metrics['timestamp'])
    metrics['date'] = metrics['timestamp'].dt.date
    metrics = metrics.sort_values('timestamp', ascending=False).drop_duplicates(subset=['mbid', 'target_id', 'date'])
    return artists, metrics

artists, metrics = load_and_preprocess_data()

if artists is None:
    st.title("Music Intelligence Platform")
    st.warning("No data found. Please run the Airflow pipeline.")
    st.stop()

# Pre-processing
artist_metrics = metrics[metrics['type'] == 'artist_global']
latest_metrics = artist_metrics.sort_values('timestamp', ascending=False).drop_duplicates(subset=['mbid'])
df_full = pd.merge(artists, latest_metrics, on="mbid")

# Sidebar
st.sidebar.title("Navigation")
selected_genre = st.sidebar.multiselect("Genres", sorted(df_full['genre'].unique()), default=df_full['genre'].unique())
df_filtered = df_full[df_full['genre'].isin(selected_genre)]

# --- Main Layout ---
tab1, tab2, tab3, tab4 = st.tabs(["Global Reach", "Artist Analysis", "Growth Trends", "Data Export"])

with tab1:
    st.header("Global Listener Distribution")
    c1, c2, c3 = st.columns(3)
    c1.metric("Tracked Artists", f"{len(df_filtered):,}")
    c2.metric("Total Listeners", f"{df_filtered['listeners'].sum():,.0f}")
    c3.metric("Avg Playcount/Artist", f"{df_filtered['playcount'].mean():,.0f}")

    df_map = df_filtered.groupby('country_name')['listeners'].sum().reset_index()
    fig_map = px.choropleth(df_map, locations="country_name", locationmode='country names',
                            color="listeners", color_continuous_scale="Viridis",
                            template="plotly_dark", height=600)
    st.plotly_chart(fig_map, use_container_width=True)

with tab2:
    st.header("Artist Profile")
    sel_artist = st.selectbox("Select Artist", sorted(df_filtered['name'].unique()))
    art_info = df_filtered[df_filtered['name'] == sel_artist].iloc[0]
    
    col_a, col_b = st.columns(2)
    with col_a:
        st.write(f"**Genre:** {art_info['genre']}")
        st.write(f"**Country:** {art_info['country_name']}")
        st.write(f"**Total Listeners:** {art_info['listeners']:,.0f}")
        st.write(f"**Total Playcount:** {art_info['playcount']:,.0f}")
    with col_b:
        # Simple comparison chart
        fig_bar = px.bar(x=['Listeners', 'Playcount'], y=[art_info['listeners'], art_info['playcount']], 
                         template="plotly_dark", title="Audience Engagement")
        st.plotly_chart(fig_bar, use_container_width=True)

with tab3:
    st.header("Market Growth Trends")
    df_time = df_filtered.groupby([df_filtered['timestamp'].dt.floor('D'), 'genre'])['listeners'].sum().reset_index()
    fig_time = px.line(df_time, x='timestamp', y='listeners', color='genre', template="plotly_dark")
    st.plotly_chart(fig_time, use_container_width=True)

with tab4:
    st.header("Export Hub")
    st.write("Export clean datasets (MusicBrainz + Last.fm).")
    st.download_button("Download Artist Data (CSV)", df_full.to_csv(index=False), "artists.csv", "text/csv")
    st.download_button("Download Metrics History (CSV)", metrics.to_csv(index=False), "metrics.csv", "text/csv")
