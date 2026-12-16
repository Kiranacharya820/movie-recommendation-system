import streamlit as st

def set_page_style():
    """Apply global styles to the Streamlit page."""
    st.markdown(
        """
        <style>
        .stApp {
            background: radial-gradient(circle at top, #23152e 0%, #121218 55%, #0b0b0f 100%);
            color: #f5f5f5;
        }
        .stApp p, .stApp label, .stApp span, .stApp h1, .stApp h2, .stApp h3, .stApp h4 {
            color: #f5f5f5;
        }
        .stTextInput>div>div>input {
            background-color: #1f1f29;
            color: #ffffff;
            border: 1px solid #3a3a4a;
        }
        .stSelectbox>div>div {
            background-color: #1f1f29;
            color: #ffffff;
        }
        .stButton>button {
            background-color: #FF5733;
            color: white;
            border: none;
            border-radius: 8px;
            font-size: 16px;
            font-weight: 600;
            padding: 10px 16px;
            width: 100%;
        }
        .stButton>button:hover {
            background-color: #ff784e;
            color: white;
        }
        img.poster-img {
            width: 100%;
            aspect-ratio: 2 / 3;
            object-fit: cover;
            border-radius: 12px;
            transition: transform 0.3s ease-in-out;
            box-shadow: 0px 4px 10px rgba(255, 87, 51, 0.35);
        }
        img.poster-img:hover {
            transform: scale(1.03);
            box-shadow: 0px 8px 18px rgba(255, 87, 51, 0.55);
        }
        .movie-card {
            background: rgba(20, 20, 28, 0.9);
            border: 1px solid rgba(255, 87, 51, 0.28);
            padding: 12px;
            border-radius: 12px;
            text-align: center;
            height: 100%;
            display: flex;
            flex-direction: column;
            justify-content: space-between;
        }
        .movie-title {
            font-weight: 700;
            font-size: 15px;
            color: #ffffff;
            margin: 0 0 8px 0;
            min-height: 2.8em;
        }
        .rating-badge {
            display: inline-block;
            background: rgba(255, 193, 7, 0.16);
            border: 1px solid rgba(255, 193, 7, 0.45);
            color: #ffd54f;
            font-weight: 700;
            font-size: 13px;
            padding: 3px 10px;
            border-radius: 999px;
            margin: 10px 0 6px 0;
        }
        .meta-line {
            color: #a9a9ba;
            font-size: 12px;
            margin-bottom: 6px;
        }
        .movie-overview {
            color: #c7c7d1;
            font-size: 12px;
            margin: 6px 0 10px 0;
            text-align: left;
            line-height: 1.4;
        }
        a.trailer-btn, a.trailer-btn:visited {
            display: inline-block;
            width: 100%;
            box-sizing: border-box;
            background: linear-gradient(90deg, #e50914 0%, #ff5733 100%);
            color: #ffffff !important;
            text-decoration: none;
            font-weight: 700;
            font-size: 13px;
            padding: 8px 12px;
            border-radius: 8px;
            margin-top: 6px;
            transition: opacity 0.2s ease-in-out;
        }
        a.trailer-btn:hover {
            opacity: 0.9;
            color: #ffffff !important;
        }
        .spotlight-card {
            background: rgba(24, 24, 34, 0.88);
            border: 1px solid rgba(255, 87, 51, 0.35);
            border-radius: 14px;
            padding: 16px;
            margin: 10px 0 18px 0;
        }
        .poster-fallback {
            aspect-ratio: 2 / 3;
            width: 100%;
            border-radius: 12px;
            background: linear-gradient(160deg, #2b1a3d 0%, #1a1a26 60%, #3a1919 100%);
            border: 1px solid rgba(255, 87, 51, 0.45);
            display: flex;
            flex-direction: column;
            align-items: center;
            justify-content: center;
            padding: 16px;
            box-sizing: border-box;
            color: #ffffff;
            font-weight: 700;
            font-size: 16px;
            text-align: center;
            box-shadow: 0px 4px 8px rgba(255, 87, 51, 0.3);
        }
        .poster-fallback-icon {
            font-size: 36px;
            margin-bottom: 10px;
        }
        @keyframes reel {
            0% { transform: rotate(0deg); }
            100% { transform: rotate(360deg); }
        }
        .reel {
            width: 50px;
            height: 50px;
            animation: reel 3s linear infinite;
            box-shadow: none;
        }
        </style>
        """,
        unsafe_allow_html=True
    )

def display_header():
    """Display the app header."""
    st.markdown("<h1 style='text-align: center; color: #FF5733;'>🎥 Movie Recommender System 🎬</h1>", unsafe_allow_html=True)
    st.markdown("<p style='text-align: center;'><img class='reel' src='https://cdn-icons-png.flaticon.com/512/3616/3616952.png'></p>", unsafe_allow_html=True)
    st.markdown("<h4 style='text-align: center; color: #bbb;'>Find similar movies based on your favorite choice!</h4>", unsafe_allow_html=True)
