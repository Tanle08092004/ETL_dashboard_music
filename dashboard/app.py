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
    # Keep the latest record for each artist per day
    metrics = metrics.sort_values('timestamp', ascending=False).drop_duplicates(subset=['mbid', 'date'])
    return artists, metrics

artists, metrics = load_and_preprocess_data()

if artists is None:
    st.title("Music Intelligence Platform")
    st.warning("No data found. Please run the Airflow pipeline.")
    st.stop()

# Pre-processing Global State
latest_metrics = metrics.sort_values('timestamp', ascending=False).drop_duplicates(subset=['mbid'])
df_full = pd.merge(artists, latest_metrics, on="mbid")

# Sidebar
st.sidebar.title("Data Controls")
selected_genres = st.sidebar.multiselect("Select Genres", sorted(df_full['genre_x'].unique() if 'genre_x' in df_full else df_full['genre'].unique()), 
                                        default=df_full['genre_x'].unique() if 'genre_x' in df_full else df_full['genre'].unique())
df_filtered = df_full[df_full['genre_x'].isin(selected_genres) if 'genre_x' in df_full else df_full['genre'].isin(selected_genres)]

# --- Main Layout ---
tab_market, tab_artist, tab_geo, tab_export = st.tabs([
    "Global Market Analysis", "Artist Portfolio", "Geographic Insights", "Data Export"
])

with tab_market:
    st.header("Industry Overview & Sector Analysis")
    
    # Global KPI Row
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Total Market Artists", f"{len(df_full):,}")
    m2.metric("Total Global Listeners", f"{df_full['listeners'].sum():,.0f}")
    m3.metric("Filtered Segment Listeners", f"{df_filtered['listeners'].sum():,.0f}")
    m4.metric("Market Avg Release", f"{df_full['release_count'].mean():,.1f}")

    col1, col2 = st.columns(2)
    with col1:
        st.subheader("Market Share by Genre (Listeners)")
        genre_dist = df_full.groupby('genre_x' if 'genre_x' in df_full else 'genre')['listeners'].sum().reset_index()
        fig_pie = px.pie(genre_dist, values='listeners', names='genre_x' if 'genre_x' in genre_dist else 'genre', 
                         template="plotly_dark", hole=0.4, color_discrete_sequence=px.colors.qualitative.Pastel)
        st.plotly_chart(fig_pie, use_container_width=True)

    with col2:
        st.subheader("Genre Dominance Treemap")
        # Treemap showing Genre -> Artist hierarchy
        fig_tree = px.treemap(df_filtered, path=['genre_x' if 'genre_x' in df_filtered else 'genre', 'name'], 
                              values='listeners', template="plotly_dark", color='listeners',
                              color_continuous_scale='Viridis')
        st.plotly_chart(fig_tree, use_container_width=True)

    st.subheader("Industry Growth Trends")
    df_time = metrics.groupby(['date', 'genre'])['listeners'].sum().reset_index()
    fig_line = px.line(df_time, x='date', y='listeners', color='genre', template="plotly_dark",
                       title="Listener Growth by Industry Segment")
    st.plotly_chart(fig_line, use_container_width=True)

with tab_artist:
    st.header("Deep Artist Intelligence")
    sel_artist = st.selectbox("Select Artist to Analyze", sorted(df_filtered['name'].unique()))
    art_info = df_filtered[df_filtered['name'] == sel_artist].iloc[0]
    
    c_a, c_b, c_c = st.columns(3)
    c_a.metric("Artist Rank in Genre", "Top 10%") # Placeholder logic
    c_b.metric("Total Playcount", f"{art_info['playcount']:,.0f}")
    c_c.metric("Audience Loyalty", f"{art_info['playcount']/art_info['listeners']:.1f}x")

    st.write(f"**Artist Genre:** {art_info['genre_x'] if 'genre_x' in art_info else art_info['genre']} | **Origin:** {art_info['country_name']}")
    
    # Radar Chart for multi-dimensional analysis
    radar_metrics = ['listeners', 'playcount', 'release_count']
    # Normalize for radar comparison
    max_vals = df_full[radar_metrics].max()
    normalized_vals = [art_info[m]/max_vals[m] for m in radar_metrics]
    
    fig_radar = go.Figure()
    fig_radar.add_trace(go.Scatterpolar(r=normalized_vals, theta=radar_metrics, fill='toself', name=sel_artist))
    fig_radar.update_layout(polar=dict(radialaxis=dict(visible=True, range=[0, 1])), template="plotly_dark")
    st.plotly_chart(fig_radar, use_container_width=True)

with tab_geo:
    st.header("Geographic Market Distribution")
    df_map = df_filtered.groupby('country_name')['listeners'].sum().reset_index()
    fig_map = px.choropleth(df_map, locations="country_name", locationmode='country names',
                            color="listeners", color_continuous_scale="Viridis",
                            template="plotly_dark", height=700)
    st.plotly_chart(fig_map, use_container_width=True)

with tab_export:
    st.header("Corporate Data Export")
    st.write("Download consolidated datasets for advanced BI tools.")
    st.download_button("Full Market Dataset (CSV)", df_full.to_csv(index=False), "market_data.csv", "text/csv")
    st.download_button("Time-series Analytics (CSV)", metrics.to_csv(index=False), "timeseries_data.csv", "text/csv")
