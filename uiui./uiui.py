# nifty50_app.py

import streamlit as st
import pandas as pd
import requests
from streamlit_autorefresh import st_autorefresh

st.set_page_config(page_title="NIFTY 50 Live Dashboard", layout="wide")

st.title("📊 NIFTY 50 – Live Updating Dashboard")

# ---------- SETTINGS ----------
AUTO_REFRESH_DEFAULT = True        # default auto-refresh state
REFRESH_INTERVAL_SECONDS = 30      # seconds

# Toggle for auto-refresh
auto_refresh = st.sidebar.checkbox("Auto refresh", value=AUTO_REFRESH_DEFAULT)
refresh_interval = st.sidebar.slider("Refresh interval (seconds)", min_value=10, max_value=300, value=REFRESH_INTERVAL_SECONDS, step=5)

# If auto-refresh enabled, call st_autorefresh
if auto_refresh:
    # interval is in milliseconds
    st_autorefresh(interval=refresh_interval * 1000, key="nifty_autorefresh")

# ---------- DATA FETCHING ----------
@st.cache_data(ttl=60)  # cache for 60 seconds
def get_nifty50_data():
    """
    Fetch NIFTY 50 data from the NSE JSON endpoint.
    Note: NSE can block frequent programmatic requests; use responsibly.
    """
    # Use a session and set headers (Referer + User-Agent help)
    session = requests.Session()
    session.headers.update({
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": "https://www.nseindia.com/",
    })

    # First hit NSE homepage to set cookies (helps avoid 403 sometimes)
    try:
        session.get("https://www.nseindia.com", timeout=10)
    except Exception:
        # ignore failures to get homepage cookies; continue to API call
        pass

    url = "https://www.nseindia.com/api/equity-stockIndices?index=NIFTY%2050"
    resp = session.get(url, timeout=10)
    resp.raise_for_status()
    payload = resp.json()

    stocks = payload.get("data", [])
    if not stocks:
        return pd.DataFrame()  # empty

    df = pd.DataFrame(stocks)

    # Select & rename useful columns, but keep extras in case
    cols = {
        "symbol": "Symbol",
        "identifier": "Identifier",
        "open": "Open",
        "dayHigh": "DayHigh",
        "dayLow": "DayLow",
        "lastPrice": "LastPrice",
        "previousClose": "PreviousClose",
        "change": "Change",
        "pChange": "PercentChange",
        "totalTradedVolume": "TotalTradedVolume",
        "totalTradedValue": "TotalTradedValue",
        "yearHigh": "52WeekHigh",
        "yearLow": "52WeekLow",
        "perChange365d": "1Y_PercentChange",
        "perChange30d": "30D_PercentChange",
    }
    available = {k: v for k, v in cols.items() if k in df.columns}
    df = df[list(available.keys())].rename(columns=available)

    # Convert numeric-like columns to numeric where possible
    for c in ["Open", "DayHigh", "DayLow", "LastPrice", "PreviousClose", "Change", "PercentChange", "TotalTradedVolume", "TotalTradedValue"]:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")

    return df

# ---------- UI / Display ----------
try:
    df = get_nifty50_data()
    if df.empty:
        st.warning("No data returned from NSE. Try again in a moment.")
    else:
        st.success("✅ Live Nifty 50 data fetched!")

        # Top metrics
        col1, col2, col3 = st.columns(3)
        col1.metric("Total Stocks", len(df))
        gainers = df[df["Change"] > 0].shape[0] if "Change" in df.columns else 0
        losers = df[df["Change"] < 0].shape[0] if "Change" in df.columns else 0
        col2.metric("Gainers", gainers)
        col3.metric("Losers", losers)

        # Search / filter
        with st.expander("Filters & Search", expanded=True):
            search = st.text_input("Search symbol or identifier (case-insensitive)", "")
            min_price = st.number_input("Min Last Price (₹)", min_value=0.0, value=0.0, step=1.0)
            max_price = st.number_input("Max Last Price (₹)", min_value=0.0, value=0.0, step=1.0, help="Set 0 for no max filter")

        df_display = df.copy()
        if search:
            mask = df_display.apply(lambda row: search.lower() in str(row.astype(str).values).lower(), axis=1)
            df_display = df_display[mask]
        if "LastPrice" in df_display.columns and min_price > 0:
            df_display = df_display[df_display["LastPrice"] >= min_price]
        if "LastPrice" in df_display.columns and max_price > 0:
            df_display = df_display[df_display["LastPrice"] <= max_price]

        # Sorting
        sort_options = [c for c in df_display.columns]
        sort_col = st.selectbox("Sort by", options=sort_options, index=sort_options.index("PercentChange") if "PercentChange" in sort_options else 0)
        ascending = st.radio("Order", options=["Descending", "Ascending"]) == "Ascending"
        df_display = df_display.sort_values(by=sort_col, ascending=ascending)

        st.dataframe(df_display.reset_index(drop=True), use_container_width=True)

        # Charts
        st.subheader("Top Movers")
        colg, coll = st.columns(2)
        if "PercentChange" in df.columns:
            top_gainers = df.nlargest(10, "PercentChange")[["Symbol", "PercentChange"]].set_index("Symbol")
            top_losers = df.nsmallest(10, "PercentChange")[["Symbol", "PercentChange"]].set_index("Symbol")
            with colg:
                st.write("Top 10 Gainers (by %)")
                st.bar_chart(top_gainers)
            with coll:
                st.write("Top 10 Losers (by %)")
                st.bar_chart(top_losers)
        else:
            st.info("Percent change data not available for charts.")

except requests.HTTPError as http_err:
    st.error(f"HTTP error while fetching data: {http_err}")
except Exception as e:
    st.error(f"An error occurred: {e}")

st.caption("⚠️ Use responsibly — frequent requests to NSE may be rate-limited. This app is for educational/demo use only.")
