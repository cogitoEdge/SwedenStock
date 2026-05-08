# app.py

import streamlit as st
import pandas as pd
import requests
import plotly.express as px
import psycopg2
from psycopg2.extras import RealDictCursor

# =====================================================
# KONFIGURATION
# =====================================================

API_URL = "https://stockprize-production.up.railway.app/get-prices"

DB_URL = "postgresql://postgres:NPUPSJvAhCxiJxjTdszbScWQEMcGWPLx@ballast.proxy.rlwy.net:26865/railway"

# =====================================================
# STREAMLIT
# =====================================================

st.set_page_config(
    page_title="Stock Price Viewer",
    layout="wide"
)

st.title("Aktiekurser")

# =====================================================
# SÖKFUNKTION MOT POSTGRESQL
# =====================================================

@st.cache_data(ttl=300)
def search_symbols(search_value):
    """
    Söker både på:
    - symbol
    - company_name
    """

    conn = psycopg2.connect(DB_URL)

    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:

            sql = """
                SELECT
                    symbol,
                    company_name
                FROM symbols_se
                WHERE
                    UPPER(symbol) LIKE UPPER(%s)
                    OR
                    UPPER(company_name) LIKE UPPER(%s)
                ORDER BY symbol;
            """

            like_value = f"{search_value}%"

            cur.execute(sql, (like_value, like_value))

            rows = cur.fetchall()

            return rows

    finally:
        conn.close()

# =====================================================
# API-ANROP
# =====================================================

def fetch_prices(ticker, start, end, api_key):

    params = {
        "ticker": ticker,
        "start": start.isoformat(),
        "end": end.isoformat()
    }

    headers = {
        "X-API-Key": api_key
    }

    response = requests.get(
        API_URL,
        params=params,
        headers=headers,
        timeout=30
    )

    response.raise_for_status()

    return response.json()

# =====================================================
# SIDEBAR
# =====================================================

with st.sidebar:

    st.header("Parametrar")

    # ---------------------------------------------
    # Sök ticker
    # ---------------------------------------------

    search_text = st.text_input(
        "Sök ticker eller bolagsnamn",
        placeholder="Ex: V, VOL, VOLVO..."
    ).strip()

    selected_ticker = None

    if search_text:

        results = search_symbols(search_text)

        if results:

            options = [
                f"{row['symbol']} - {row['company_name']}"
                for row in results
            ]

            selected_option = st.selectbox(
                "Välj ticker",
                options
            )

            selected_ticker = selected_option.split(" - ")[0]

        else:
            st.warning("Ingen träff hittades.")

    # ---------------------------------------------
    # Datum
    # ---------------------------------------------

    start = st.date_input("Startdatum")
    end = st.date_input("Slutdatum")

    # ---------------------------------------------
    # API-nyckel
    # ---------------------------------------------

    api_key = st.text_input(
        "API-nyckel",
        type="password"
    )

    # ---------------------------------------------
    # Knapp
    # ---------------------------------------------

    run = st.button("Hämta data")

# =====================================================
# HÄMTA DATA
# =====================================================

if run:

    if not selected_ticker:
        st.error("Du måste välja en ticker.")
        st.stop()

    if start > end:
        st.error("Startdatum kan inte vara efter slutdatum.")
        st.stop()

    if not api_key:
        st.error("Du måste ange API-nyckel.")
        st.stop()

    try:

        with st.spinner("Hämtar aktiedata..."):

            data = fetch_prices(
                selected_ticker,
                start,
                end,
                api_key
            )

        if not data:
            st.warning("Ingen data hittades.")
            st.stop()

        # =================================================
        # DataFrame
        # =================================================

        df = pd.DataFrame(data)

        df.columns = [c.lower() for c in df.columns]

        # Försök hitta rätt close-kolumn
        close_col = None

        for candidate in [
            "closing_price",
            "closing",
            "close"
        ]:
            if candidate in df.columns:
                close_col = candidate
                break

        if "date" not in df.columns:
            st.error("Kolumnen 'date' saknas.")
            st.stop()

        if close_col is None:
            st.error(
                f"Kunde inte hitta closing-kolumn. "
                f"API returnerade: {list(df.columns)}"
            )
            st.stop()

        # =================================================
        # Datatyper
        # =================================================

        df["date"] = pd.to_datetime(df["date"])

        df = df.sort_values("date")

        # =================================================
        # Rubrik
        # =================================================

        st.subheader(
            f"{selected_ticker} från {start} till {end}"
        )

        # =================================================
        # Graf
        # =================================================

        fig = px.line(
            df,
            x="date",
            y=close_col,
            markers=True,
            title=f"Stängningskurs för {selected_ticker}"
        )

        fig.update_layout(
            xaxis_title="Datum",
            yaxis_title="Pris",
            hovermode="x unified"
        )

        st.plotly_chart(
            fig,
            use_container_width=True
        )

        # =================================================
        # Rådata
        # =================================================

        with st.expander("Visa rådata"):

            st.dataframe(
                df,
                use_container_width=True
            )

    except requests.exceptions.HTTPError as e:

        st.error(f"API-fel: {e}")

        try:
            st.text(e.response.text)
        except:
            pass

    except psycopg2.Error as e:

        st.error(f"Databasfel: {e}")

    except Exception as e:

        st.error(f"Fel: {e}")