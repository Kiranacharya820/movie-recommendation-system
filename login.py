import streamlit as st
import pickle
import os

USER_DATA_FILE = "users.pkl"


def load_users():
    """Load stored username-to-password mapping from disk."""
    if os.path.exists(USER_DATA_FILE):
        try:
            with open(USER_DATA_FILE, "rb") as f:
                data = pickle.load(f)
                if isinstance(data, dict):
                    return data
        except (pickle.UnpicklingError, EOFError, OSError):
            return {}
    return {}


def save_users(users):
    """Persist the username-to-password mapping to disk."""
    with open(USER_DATA_FILE, "wb") as f:
        pickle.dump(users, f)


def login_page():
    """Render login and account registration views."""
    st.title("🔐 Login to Movie Recommender")
    option = st.radio("Select an option", ("Login", "Create Account"))

    if "logged_in" not in st.session_state:
        st.session_state.logged_in = False
        st.session_state.username = ""

    users = load_users()

    if option == "Login":
        username = st.text_input("Username")
        password = st.text_input("Password", type="password")

        if st.button("Login"):
            if username in users and users[username] == password:
                st.session_state.logged_in = True
                st.session_state.username = username
                st.success(f"Welcome, {username}!")
                st.rerun()
            else:
                st.error("Invalid credentials. Please try again.")

    elif option == "Create Account":
        new_username = st.text_input("Choose a Username")
        new_password = st.text_input("Choose a Password", type="password")

        if st.button("Register"):
            clean_username = new_username.strip()
            if not clean_username or not new_password:
                st.error("Username and password cannot be empty.")
            elif clean_username in users:
                st.error("Username already exists. Choose a different one.")
            else:
                users[clean_username] = new_password
                save_users(users)
                st.success("Account created successfully! You can now log in.")
