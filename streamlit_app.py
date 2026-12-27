"""Streamlit app for scraping and exploring YallaKora football match details."""

from datetime import date
from pathlib import Path

import pandas as pd
import requests
import streamlit as st
from bs4 import BeautifulSoup

BASE_DIR = Path(__file__).resolve().parent
SAMPLE_CSV_PATH = BASE_DIR / "matches-details.csv"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "ar,en-US;q=0.9,en;q=0.8",
}

st.set_page_config(
    page_title="YallaKora Match Scraper",
    page_icon="⚽",
    layout="wide",
)


def scrape_yallakora(selected_date: date) -> tuple[pd.DataFrame, str | None]:
    """Scrape all matches (finished, live, and upcoming) from YallaKora for a given date."""
    date_str = selected_date.strftime("%m/%d/%Y")
    url = f"https://www.yallakora.com/match-center/?date={date_str}"

    try:
        resp = requests.get(url, headers=HEADERS, timeout=15)
        resp.raise_for_status()
    except requests.RequestException as exc:
        return pd.DataFrame(), f"Failed to fetch YallaKora for {date_str}: {exc}"

    soup = BeautifulSoup(resp.content, "lxml")
    championships = soup.find_all("div", {"class": "matchCard"})

    if not championships:
        return (
            pd.DataFrame(),
            f"No matches found on YallaKora for {date_str}. Try another date or check the saved dataset tab.",
        )

    matches_details: list[dict] = []

    for championship in championships:
        title_el = championship.find("h2")
        championship_title = title_el.text.strip() if title_el else "Unknown Championship"

        # Match finished, live, and upcoming items (all share the 'liItem' class)
        all_matches = championship.find_all("div", class_="liItem")

        for match in all_matches:
            team_a_el = match.find("div", class_="teamA")
            team_b_el = match.find("div", class_="teamB")
            if not team_a_el or not team_b_el:
                continue

            team_a = team_a_el.text.strip()
            team_b = team_b_el.text.strip()

            mresult = match.find("div", class_="MResult")
            scores = mresult.find_all("span", class_="score") if mresult else []
            if len(scores) >= 2:
                score = f"{scores[0].text.strip()} - {scores[1].text.strip()}"
            else:
                score = "- : -"

            time_el = mresult.find("span", class_="time") if mresult else None
            match_time = time_el.text.strip() if time_el else "TBD"

            status_el = match.find("div", class_="matchStatus")
            status = status_el.text.strip() if status_el else ""

            matches_details.append(
                {
                    "Championship": championship_title,
                    "Team A": team_a,
                    "Score": score,
                    "Team B": team_b,
                    "Match Time": match_time,
                    "Status": status,
                }
            )

    return pd.DataFrame(matches_details), None


def render_matches(df: pd.DataFrame, download_name: str, key_prefix: str) -> None:
    """Display filters, KPIs, match table, championship chart, and UTF-8 CSV download."""
    if df.empty:
        st.info("No match data to display.")
        return

    # Normalize column name if loaded from saved CSV
    df = df.rename(columns={"Championship title": "Championship"}).copy()

    f1, f2 = st.columns([1.4, 1.6])
    with f1:
        champs = ["All"] + sorted(df["Championship"].dropna().astype(str).unique().tolist())
        selected_champ = st.selectbox("Filter by Championship", champs, key=f"{key_prefix}_champ")
    with f2:
        team_query = st.text_input(
            "Search by team name",
            key=f"{key_prefix}_team",
            placeholder="e.g. الأهلي, الزمالك, Arsenal, Real Madrid...",
        )

    filtered = df.copy()
    if selected_champ != "All":
        filtered = filtered[filtered["Championship"].astype(str) == selected_champ]
    if team_query.strip():
        mask = filtered["Team A"].astype(str).str.contains(
            team_query, case=False, na=False
        ) | filtered["Team B"].astype(str).str.contains(team_query, case=False, na=False)
        filtered = filtered[mask]

    m1, m2, m3 = st.columns(3)
    m1.metric("Matches", len(filtered))
    m2.metric("Championships", filtered["Championship"].nunique())
    unique_teams = pd.concat([filtered["Team A"], filtered["Team B"]]).nunique()
    m3.metric("Teams", int(unique_teams))

    st.dataframe(filtered, use_container_width=True, hide_index=True)

    # UTF-8 with BOM so Arabic text opens cleanly in Microsoft Excel
    csv_bytes = filtered.to_csv(index=False).encode("utf-8-sig")
    st.download_button(
        label="Download CSV (Excel / Arabic-ready)",
        data=csv_bytes,
        file_name=download_name,
        mime="text/csv",
        key=f"{key_prefix}_dl",
    )

    if len(filtered) > 0:
        st.subheader("Matches per Championship")
        st.bar_chart(filtered["Championship"].value_counts().head(12))


@st.cache_data
def load_saved_csv(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, encoding="utf-8-sig")


# --- UI ---
st.title("⚽ YallaKora Match Details Scraper")
st.write(
    "Pick any date to scrape football matches, scores, kick-off times, and championships from **YallaKora.com**, and export them to CSV."
)

tab_live, tab_saved = st.tabs(["🔍 Live Date Scraper", "📊 Explore Saved CSV"])

with tab_live:
    with st.form("yallakora_form"):
        c1, c2 = st.columns([2, 1])
        with c1:
            selected_date = st.date_input("Select Match Date", value=date.today())
        with c2:
            st.write("")
            st.write("")
            submitted = st.form_submit_button("Fetch Matches", type="primary", use_container_width=True)

    if submitted:
        with st.spinner(f"Fetching matches for {selected_date.strftime('%Y-%m-%d')}..."):
            df_live, err = scrape_yallakora(selected_date)
        if err:
            st.warning(err)
        st.session_state["yk_df"] = df_live
        st.session_state["yk_date"] = selected_date.strftime("%Y-%m-%d")

    if "yk_df" in st.session_state and not st.session_state["yk_df"].empty:
        d_slug = st.session_state.get("yk_date", "matches")
        render_matches(
            st.session_state["yk_df"],
            download_name=f"yallakora_matches_{d_slug}.csv",
            key_prefix="live",
        )

with tab_saved:
    if SAMPLE_CSV_PATH.exists():
        saved_df = load_saved_csv(SAMPLE_CSV_PATH)
        render_matches(
            saved_df,
            download_name="matches-details.csv",
            key_prefix="saved",
        )
    else:
        st.info(
            "Place `matches-details.csv` in the same folder as `app.py` to preview the saved sample dataset."
        )
