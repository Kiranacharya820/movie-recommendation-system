from concurrent.futures import ThreadPoolExecutor
import html
import os
import pickle
import re
import time
import unicodedata
import urllib.parse

import numpy as np
import pandas as pd
import requests
import streamlit as st
from sklearn.feature_extraction.text import CountVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from design import display_header, set_page_style
from login import login_page

st.set_page_config(page_title="🎬 Movie Recommender", layout="wide")
set_page_style()

# TMDB API Key
TMDB_API_KEY = "8265bd1679663a7ea12ac168da84d2e8"
MOVIES_PKL = "movies_list.pkl"
SIMILARITY_PKL = "similarity.pkl"
MOVIE_COLS = ["id", "title", "overview", "genre", "release_date", "vote_average", "vote_count"]
REQUEST_HEADERS = {"User-Agent": "Mozilla/5.0"}
MEDIA_CACHE_TTL_SECONDS = 3600
TMDB_RETRY_COOLDOWN_SECONDS = 300


def build_recommendation_data():
    """Build movies_list.pkl and similarity.pkl from movies.csv if missing."""
    movies = pd.read_csv("movies.csv")[MOVIE_COLS].copy()
    movies["tags"] = movies["overview"].fillna("") + " " + movies["genre"].fillna("")

    cv = CountVectorizer(max_features=10000, stop_words="english")
    vector = cv.fit_transform(movies["tags"]).toarray()
    similarity = cosine_similarity(vector).astype("float32")

    with open(MOVIES_PKL, "wb") as f:
        pickle.dump(movies, f)
    with open(SIMILARITY_PKL, "wb") as f:
        pickle.dump(similarity, f)
    return movies, similarity


def _parse_genre_set(val):
    """Parse comma-separated genre string into a set of clean genre names."""
    if pd.isna(val) or not isinstance(val, str):
        return set()
    return {g.strip() for g in val.split(",") if g.strip()}


@st.cache_resource
def load_data():
    """Load movie data, similarity matrix, and precomputed genre sets."""
    if not os.path.exists(MOVIES_PKL) or not os.path.exists(SIMILARITY_PKL):
        movies, similarity = build_recommendation_data()
    else:
        with open(MOVIES_PKL, "rb") as f:
            movies = pickle.load(f)
        with open(SIMILARITY_PKL, "rb") as f:
            similarity = pickle.load(f)

        missing_cols = [c for c in ("genre", "release_date", "vote_average", "vote_count") if c not in movies.columns]
        if missing_cols and os.path.exists("movies.csv"):
            csv_meta = pd.read_csv("movies.csv")[["id"] + missing_cols].drop_duplicates(subset=["id"])
            movies = movies.merge(csv_meta, on="id", how="left")

    genre_sets = [_parse_genre_set(v) for v in movies["genre"]]
    return movies, similarity, genre_sets


@st.cache_resource
def get_media_state():
    """Return shared in-memory cache for fetched posters, trailers, and TMDB availability."""
    return {"cache": {}, "tmdb_blocked_until": 0.0}


def _normalize_title(text):
    """Normalize title text to lowercase ASCII words for matching."""
    ascii_text = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", " ", ascii_text.lower()).strip()


def _extract_year(release_date):
    """Extract 4-digit release year from a date string, or None."""
    if pd.isna(release_date):
        return None
    match = re.match(r"(\d{4})", str(release_date).strip())
    return int(match.group(1)) if match else None


def _pick_tmdb_trailer(videos_payload):
    """Pick the best YouTube trailer URL from TMDB videos payload."""
    results = videos_payload.get("results", []) if isinstance(videos_payload, dict) else []
    yt_videos = [v for v in results if v.get("site") == "YouTube" and v.get("key")]
    for kind in ("Trailer", "Teaser"):
        for video in yt_videos:
            if video.get("type") == kind:
                return f"https://www.youtube.com/watch?v={video['key']}"
    if yt_videos:
        return f"https://www.youtube.com/watch?v={yt_videos[0]['key']}"
    return None


def _fetch_from_tmdb(movie_id, state):
    """Fetch poster and YouTube trailer from TMDB in one request if TMDB is reachable."""
    if time.time() < state["tmdb_blocked_until"]:
        return None, None

    url = (
        f"https://api.themoviedb.org/3/movie/{movie_id}"
        f"?api_key={TMDB_API_KEY}&language=en-US&append_to_response=videos"
    )
    try:
        response = requests.get(url, timeout=2.0)
        response.raise_for_status()
        data = response.json()
        poster_path = data.get("poster_path")
        poster_url = f"https://image.tmdb.org/t/p/w500/{poster_path.lstrip('/')}" if poster_path else None
        trailer_url = _pick_tmdb_trailer(data.get("videos"))
        return poster_url, trailer_url
    except requests.RequestException:
        state["tmdb_blocked_until"] = time.time() + TMDB_RETRY_COOLDOWN_SECONDS
        return None, None
    except ValueError:
        return None, None


def _fetch_imdb_poster(title, year):
    """Fetch a movie poster URL via IMDb public suggestion JSON, matching title and year."""
    norm_target = _normalize_title(title)
    slug = norm_target.replace(" ", "_")
    if not slug:
        return None

    prefix = slug[0] if slug[0].isalnum() else "x"
    url = f"https://v3.sg.media-imdb.com/suggestion/{prefix}/{urllib.parse.quote(slug)}.json"
    try:
        response = requests.get(url, timeout=3.5, headers=REQUEST_HEADERS)
        response.raise_for_status()
        items = response.json().get("d", [])
    except (requests.RequestException, ValueError):
        return None

    best_score = -1
    best_poster = None
    qid_weights = {"movie": 10, "tvMovie": 6, "short": 2, "video": 2}

    for item in items:
        image_url = (item.get("i") or {}).get("imageUrl")
        if not image_url:
            continue
        qid = item.get("qid")
        if qid not in qid_weights:
            continue

        score = qid_weights[qid]
        item_year = item.get("y")
        if year is not None and isinstance(item_year, int):
            if item_year == year:
                score += 8
            elif abs(item_year - year) == 1:
                score += 4

        item_norm = _normalize_title(item.get("l", ""))
        if item_norm == norm_target:
            score += 6
        elif norm_target in item_norm or item_norm in norm_target:
            score += 3

        if score > best_score:
            best_score = score
            best_poster = image_url

    return best_poster


def _fetch_youtube_trailer(title, year):
    """Find a direct YouTube watch URL for the movie trailer, or fall back to search URL."""
    year_part = f" {year}" if year else ""
    query = urllib.parse.quote_plus(f"{title}{year_part} official trailer")
    search_url = f"https://www.youtube.com/results?search_query={query}"
    try:
        response = requests.get(search_url, timeout=4.0, headers=REQUEST_HEADERS)
        response.raise_for_status()
        match = re.search(r'"videoId":"([a-zA-Z0-9_-]{11})"', response.text)
        if match:
            return f"https://www.youtube.com/watch?v={match.group(1)}"
    except requests.RequestException:
        pass
    return search_url


def _fetch_single_media(movie_id, title, year, state):
    """Resolve poster and trailer URL for one movie using TMDB first, then IMDb/YouTube."""
    poster_url, trailer_url = _fetch_from_tmdb(movie_id, state)
    if not poster_url:
        poster_url = _fetch_imdb_poster(title, year)
    if not trailer_url:
        trailer_url = _fetch_youtube_trailer(title, year)
    return poster_url, trailer_url


def fetch_movies_media(movie_infos):
    """Fetch poster and trailer URLs for a list of movie info dicts, using cache and threads."""
    state = get_media_state()
    cache = state["cache"]
    now = time.time()

    results = {}
    misses = []
    for info in movie_infos:
        key = info["id"]
        entry = cache.get(key)
        if entry and (now - entry["ts"]) < MEDIA_CACHE_TTL_SECONDS:
            results[key] = (entry["poster"], entry["trailer"])
        else:
            misses.append(info)

    if misses:
        with ThreadPoolExecutor(max_workers=min(6, len(misses))) as executor:
            fetched = list(
                executor.map(
                    lambda m: _fetch_single_media(m["id"], m["title"], m["year"], state),
                    misses,
                )
            )
        for info, (poster, trailer) in zip(misses, fetched):
            cache[info["id"]] = {"poster": poster, "trailer": trailer, "ts": time.time()}
            results[info["id"]] = (poster, trailer)

    return results


def extract_movie_info(row):
    """Build a normalized metadata dict from a movies DataFrame row."""
    year = _extract_year(row.get("release_date"))
    rating = row.get("vote_average")
    votes = row.get("vote_count")
    genre = "" if pd.isna(row.get("genre")) else str(row.get("genre"))
    overview = "" if pd.isna(row.get("overview")) else str(row.get("overview"))
    return {
        "id": int(row["id"]),
        "title": str(row["title"]),
        "year": year,
        "genre": genre.replace(",", ", "),
        "rating": None if pd.isna(rating) else float(rating),
        "votes": None if pd.isna(votes) else int(votes),
        "overview": overview,
    }


def recommend_same_genre(movie_title, movies, similarity, genre_sets):
    """Recommend top 5 unique movies sharing the selected movie's genres, ranked by similarity + genre overlap."""
    matches = movies[movies["title"] == movie_title].index
    if len(matches) == 0:
        return None, []
    index = int(matches[0])

    selected_info = extract_movie_info(movies.iloc[index])
    src_genres = genre_sets[index]

    overlaps = np.array([len(src_genres & gs) for gs in genre_sets], dtype=np.float32)
    unions = np.array([len(src_genres | gs) or 1 for gs in genre_sets], dtype=np.float32)
    jaccard = overlaps / unions
    scores = similarity[index] * 0.85 + jaccard * 0.15

    # Prefer candidates sharing at least 2 genres (when source has >=2 and enough matches exist), else >=1 genre
    if len(src_genres) >= 2 and int((overlaps >= 2).sum()) >= 10:
        mask = overlaps >= 2
    elif len(src_genres) >= 1 and int((overlaps >= 1).sum()) >= 6:
        mask = overlaps >= 1
    else:
        mask = np.ones(len(movies), dtype=bool)
    mask[index] = False

    candidates = np.where(mask)[0]
    ranked = candidates[np.argsort(-scores[candidates])]

    seen_titles = {movie_title.strip().lower()}
    rec_infos = []
    for idx in ranked:
        row = movies.iloc[int(idx)]
        title_key = str(row.title).strip().lower()
        if title_key in seen_titles:
            continue
        seen_titles.add(title_key)
        rec_infos.append(extract_movie_info(row))
        if len(rec_infos) == 5:
            break

    return selected_info, rec_infos


def filter_movie_titles(all_titles, search_query):
    """Filter movie titles by search query, ranking exact, prefix, and shorter word matches first."""
    query = _normalize_title(search_query)
    if not query:
        return []

    word_pattern = re.compile(r"\b" + re.escape(query))
    exact = []
    prefix = []
    word_match = []
    contains = []

    for title in all_titles:
        title_str = str(title)
        norm = _normalize_title(title_str)
        if query not in norm:
            continue
        if norm == query:
            exact.append(title_str)
        elif norm.startswith(query):
            prefix.append(title_str)
        elif word_pattern.search(norm):
            word_match.append(title_str)
        else:
            contains.append(title_str)

    prefix.sort(key=len)
    word_match.sort(key=len)
    return exact + prefix + word_match + contains


def poster_html_for(title, poster_url):
    """Render either a poster <img> or a fallback poster card."""
    safe_title = html.escape(title)
    if poster_url:
        return f'<img class="poster-img" src="{html.escape(poster_url, quote=True)}" alt="{safe_title}">'
    return (
        '<div class="poster-fallback">'
        '<div class="poster-fallback-icon">🎬</div>'
        f"<div>{safe_title}</div>"
        "</div>"
    )


def format_rating_line(info):
    """Format rating and vote count string."""
    if info["rating"] is None:
        return "⭐ Rating N/A"
    votes_str = f" ({info['votes']:,} votes)" if info["votes"] is not None else ""
    return f"⭐ {info['rating']:.1f} / 10{votes_str}"


def format_meta_line(info):
    """Format release year and genre summary."""
    parts = []
    if info["year"]:
        parts.append(str(info["year"]))
    if info["genre"]:
        parts.append(info["genre"])
    return " • ".join(parts) if parts else "Movie"


if "logged_in" not in st.session_state or not st.session_state.logged_in:
    login_page()
    st.stop()

movies, similarity, genre_sets = load_data()

user_col, logout_col = st.columns([5, 1])
with user_col:
    st.markdown(f"Signed in as **{html.escape(st.session_state.get('username', ''))}**")
with logout_col:
    if st.button("Logout"):
        st.session_state.logged_in = False
        st.session_state.username = ""
        st.rerun()

display_header()

all_titles = movies["title"].tolist()
search_query = st.text_input(
    "🔎 Search movie by title:",
    placeholder="Type any movie name (e.g. Toy Story, Iron Man, Godfather, Conjuring)...",
)

if not search_query.strip():
    st.info("👆 Type a movie name above to see its poster, rating, trailer, and top 5 same-genre recommendations.")
    st.stop()

filtered_titles = filter_movie_titles(all_titles, search_query)
if not filtered_titles:
    st.warning(f"No movies found matching '{search_query}'. Try another title.")
    st.stop()

selected_movie = filtered_titles[0]

selected_info, rec_infos = recommend_same_genre(selected_movie, movies, similarity, genre_sets)
if selected_info:
    with st.spinner("Loading posters, ratings, and trailers..."):
        media_map = fetch_movies_media([selected_info] + rec_infos)

    sel_poster, sel_trailer = media_map[selected_info["id"]]

    with st.container(border=True):
        poster_col, detail_col = st.columns([1, 3])
        with poster_col:
            st.markdown(poster_html_for(selected_info["title"], sel_poster), unsafe_allow_html=True)
        with detail_col:
            st.markdown(f"### 🎞️ {html.escape(selected_info['title'])}")
            st.markdown(
                f"<span class='rating-badge'>{html.escape(format_rating_line(selected_info))}</span>",
                unsafe_allow_html=True,
            )
            st.markdown(
                f"<div class='meta-line'>{html.escape(format_meta_line(selected_info))}</div>",
                unsafe_allow_html=True,
            )
            st.write(selected_info["overview"] or "No overview available.")
            st.markdown(
                f'<a class="trailer-btn" style="width:auto; padding:8px 18px;" '
                f'href="{html.escape(sel_trailer, quote=True)}" target="_blank" rel="noopener noreferrer">'
                f"▶ Watch Trailer on YouTube</a>",
                unsafe_allow_html=True,
            )
            if "youtube.com/watch?v=" in sel_trailer:
                with st.expander("🎬 Play Trailer Here"):
                    st.video(sel_trailer)

    genre_heading = f" ({html.escape(selected_info['genre'])})" if selected_info["genre"] else ""
    st.markdown(
        f"<h3 style='text-align: center; color: #FF5733;'>🎭 Top 5 Same-Genre Recommendations{genre_heading}</h3>",
        unsafe_allow_html=True,
    )

    cols = st.columns(5)
    for col, info in zip(cols, rec_infos):
        poster_url, trailer_url = media_map[info["id"]]
        safe_name = html.escape(info["title"])
        safe_rating = html.escape(format_rating_line(info))
        safe_meta = html.escape(format_meta_line(info))
        snippet = info["overview"][:110].rstrip() + ("..." if len(info["overview"]) > 110 else "")
        safe_overview = html.escape(snippet) if snippet else "No overview available."
        safe_trailer = html.escape(trailer_url, quote=True)

        with col:
            st.markdown(
                f"""
                <div class='movie-card'>
                    <div>
                        <p class='movie-title'>{safe_name}</p>
                        {poster_html_for(info['title'], poster_url)}
                        <div><span class='rating-badge'>{safe_rating}</span></div>
                        <div class='meta-line'>{safe_meta}</div>
                        <p class='movie-overview'>{safe_overview}</p>
                    </div>
                    <a class='trailer-btn' href='{safe_trailer}' target='_blank' rel='noopener noreferrer'>
                        ▶ Watch Trailer
                    </a>
                </div>
                """,
                unsafe_allow_html=True,
            )
