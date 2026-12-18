import base64
import logging
from pathlib import Path

import streamlit as st

from config import ADMIN_EMAIL, ADMIN_PASSWORD
from database.db import initialize_database, create_admin
from auth.auth import register_user, login_user
from auth.authorization import get_user_by_id
from chat.chat_ui import show_chat_interface
from admin.admin_dashboard import show_admin_dashboard


st.set_page_config(
    page_title="University Companion | BDU",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="expanded"
)

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent
ASSETS_DIR = BASE_DIR / "assets"


# --------------------------------------------------
# UI HELPERS (presentation only)
# --------------------------------------------------

def image_to_data_uri(path):
    """Embed a local image so it can be used inside custom HTML."""
    suffix = path.suffix.lower().lstrip(".")
    mime = "jpeg" if suffix in ("jpg", "jpeg") else suffix
    encoded = base64.b64encode(path.read_bytes()).decode()
    return f"data:image/{mime};base64,{encoded}"


# --------------------------------------------------
# GLOBAL STYLING (shared by login, student and admin screens)
# --------------------------------------------------

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

html, body, [class*="css"] {
    font-family: 'Inter', sans-serif;
}

/* ---------- App background ---------- */
.stApp {
    background:
        radial-gradient(circle at 85% 0%, #dbe9ff 0%, rgba(219,233,255,0) 45%),
        linear-gradient(180deg, #f3f8ff 0%, #e9f1fd 100%);
    color: #172b4d;
}

header[data-testid="stHeader"] { background: transparent; }
#MainMenu, footer { visibility: hidden; }

.block-container {
    padding-top: 1.6rem;
    padding-bottom: 2rem;
    max-width: 1400px;
}

/* ---------- Sidebar ---------- */
[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #0c2a63 0%, #0a1f4d 100%);
    border-right: none;
}

[data-testid="stSidebar"] * { color: #eaf1ff; }

[data-testid="stSidebar"] hr {
    border-color: rgba(255,255,255,0.14);
}

[data-testid="stSidebar"] .stButton button {
    background: transparent;
    border: none;
    color: #eaf1ff;
    border-radius: 10px;
    min-height: 44px;
    justify-content: flex-start;
    padding-left: 14px;
    font-weight: 500;
    box-shadow: none;
}

[data-testid="stSidebar"] .stButton button p {
    text-align: left;
    font-size: 14.5px;
}

[data-testid="stSidebar"] .stButton button:hover {
    background: rgba(255,255,255,0.10);
    color: white;
}

/* Active page = primary button */
[data-testid="stSidebar"] .stButton button[kind="primary"] {
    background: #1f6feb;
    color: white;
    font-weight: 700;
}

[data-testid="stSidebar"] .stButton button[kind="primary"]:hover {
    background: #3a82f2;
}

.sb-brand {
    text-align: center;
    padding: 10px 0 6px;
}

.sb-brand img {
    width: 74px;
    height: 74px;
    border-radius: 50%;
    object-fit: cover;
    background: white;
    padding: 3px;
}

.sb-brand .sb-emoji { font-size: 46px; }

.sb-brand .sb-title {
    font-size: 17px;
    font-weight: 800;
    margin-top: 8px;
    line-height: 1.25;
}

.sb-brand .sb-sub {
    font-size: 10.5px;
    letter-spacing: 1.4px;
    color: #a9c1e8 !important;
    margin-top: 3px;
}

.sb-user {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 6px 4px;
}

.sb-avatar {
    width: 38px;
    height: 38px;
    border-radius: 50%;
    background: #3b82f6;
    color: white !important;
    font-weight: 800;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
}

.sb-user .sb-name { font-weight: 700; font-size: 14px; line-height: 1.2; }
.sb-user .sb-mail { font-size: 11px; color: #a9c1e8 !important; word-break: break-all; }

/* ---------- Page headings ---------- */
.page-heading, .admin-heading {
    color: #0f2a5c;
    font-size: 28px;
    font-weight: 800;
    margin-bottom: 2px;
}

.page-subheading, .admin-subheading {
    color: #64748b;
    font-size: 14px;
    margin-bottom: 20px;
}

/* ---------- Cards (bordered containers) ---------- */
[data-testid="stVerticalBlockBorderWrapper"] {
    background: rgba(255,255,255,0.95);
    border: 1px solid #dfe8f5 !important;
    border-radius: 16px !important;
    box-shadow: 0 4px 16px rgba(30, 64, 130, 0.06);
}

[data-testid="stMetric"] {
    background: white;
    border: 1px solid #dfe8f5;
    border-radius: 14px;
    padding: 16px 18px;
    box-shadow: 0 4px 14px rgba(30, 64, 130, 0.05);
}

[data-testid="stMetricLabel"] p { color: #64748b; font-weight: 600; }
[data-testid="stMetricValue"] { color: #0f2a5c; font-weight: 800; }

/* ---------- Banner ---------- */
.welcome-banner, .admin-banner {
    background: linear-gradient(110deg, #dcebff 0%, #eaf3ff 60%, #f6faff 100%);
    border: 1px solid #d3e3fa;
    border-radius: 18px;
    padding: 24px 28px;
    margin-bottom: 22px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
}

.welcome-banner h2, .admin-banner h2 {
    color: #0f2a5c;
    font-size: 25px;
    font-weight: 800;
    margin: 0 0 6px;
    padding: 0;
}

.welcome-banner p, .admin-banner p {
    color: #3f5578;
    margin: 0;
    font-size: 14.5px;
}

.banner-bot { text-align: center; flex-shrink: 0; }
.banner-bot .bot { font-size: 64px; line-height: 1; }

.banner-bot .bubble {
    display: inline-block;
    background: #cfe2ff;
    color: #1d4ea0;
    font-size: 12px;
    font-weight: 600;
    padding: 4px 12px;
    border-radius: 14px;
    margin-bottom: 4px;
}

/* ---------- Buttons ---------- */
.stButton button,
.stDownloadButton button,
.stFormSubmitButton button {
    border-radius: 10px;
    min-height: 44px;
    font-weight: 700;
}

.stButton button[kind="primary"],
.stFormSubmitButton button,
.stDownloadButton button {
    background: #0f2a66;
    color: white;
    border: none;
}

.stButton button[kind="primary"]:hover,
.stFormSubmitButton button:hover,
.stDownloadButton button:hover {
    background: #1d4ea0;
    color: white;
}

.stButton button[kind="secondary"] {
    border: 1px solid #c9d8ef;
}

/* ---------- Inputs ---------- */
.stTextInput label, .stSelectbox label {
    color: #314766 !important;
    font-weight: 600 !important;
}

.stTextInput input {
    border-radius: 10px;
    border: 1px solid #d6e1f1;
    min-height: 46px;
    background: #fbfdff;
}

[data-testid="stFileUploader"] section {
    border: 1.5px dashed #9bbbea;
    background: #f3f8ff;
    border-radius: 12px;
}

/* ---------- Chat ---------- */
[data-testid="stChatMessage"] {
    background: white;
    border: 1px solid #dfe8f5;
    border-radius: 16px;
    padding: 14px 18px;
    box-shadow: 0 3px 10px rgba(30, 64, 130, 0.05);
}

[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {
    background: #dbeafe;
    flex-direction: row-reverse;
    text-align: right;
    margin-left: 18%;
}

[data-testid="stChatInput"] {
    border-radius: 14px;
}

[data-testid="stExpander"] {
    border: 1px solid #dfe8f5;
    border-radius: 12px;
    background: #f5f9ff;
}

/* ---------- Auth page ---------- */
.auth-brand-panel {
    background:
        radial-gradient(circle at 20% 10%, #ffffff 0%, rgba(255,255,255,0) 55%),
        linear-gradient(160deg, #e6f0ff 0%, #c9defa 100%);
    border: 1px solid #d3e3fa;
    border-radius: 24px;
    padding: 34px 28px 0;
    min-height: 640px;
    text-align: center;
    overflow: hidden;
    display: flex;
    flex-direction: column;
    align-items: center;
}

.auth-brand-panel img.logo {
    width: 130px;
    height: 130px;
    object-fit: contain;
}

.auth-brand-panel h1 {
    color: #0f2a5c;
    font-size: 30px;
    line-height: 1.2;
    font-weight: 800;
    margin: 14px 0 6px;
}

.auth-brand-panel .tagline {
    color: #1d4ea0;
    font-style: italic;
    font-size: 17px;
    font-weight: 500;
    letter-spacing: 1px;
}

.auth-brand-panel img.campus {
    width: 112%;
    margin-top: auto;
    border-radius: 18px 18px 0 0;
    box-shadow: 0 -6px 24px rgba(15, 42, 92, 0.15);
}

.auth-title {
    color: #0f2a5c;
    font-size: 30px;
    font-weight: 800;
    margin-bottom: 4px;
}

.auth-subtitle {
    color: #475f85;
    font-size: 14px;
    font-weight: 500;
    margin-bottom: 20px;
}

.auth-card-title {
    color: #0f2a5c;
    font-size: 21px;
    font-weight: 800;
    text-align: center;
    margin-bottom: 2px;
}

.auth-card-sub {
    color: #64748b;
    font-size: 13.5px;
    text-align: center;
    margin-bottom: 14px;
}

[data-testid="stForm"] {
    border: none;
    padding: 0;
}

.auth-footer {
    color: #8794a8;
    text-align: center;
    font-size: 12px;
    margin-top: 22px;
}

@media (max-width: 900px) {
    .auth-brand-panel { min-height: auto; padding: 24px 18px 0; }
}
</style>
""", unsafe_allow_html=True)


# --------------------------------------------------
# DATABASE INITIALIZATION
# --------------------------------------------------

initialize_database()

if not ADMIN_EMAIL or not ADMIN_PASSWORD:
    st.error("Admin email or password is missing. Please check your .env file.")
    st.stop()

create_admin(ADMIN_EMAIL, ADMIN_PASSWORD)


# --------------------------------------------------
# SESSION INITIALIZATION
# --------------------------------------------------

if "user" not in st.session_state:
    st.session_state.user = None

if "auth_mode" not in st.session_state:
    st.session_state.auth_mode = "login"


# --------------------------------------------------
# SESSION SECURITY VALIDATION
# --------------------------------------------------

if st.session_state.user is not None:
    try:
        session_user = st.session_state.user
        user_id = session_user.get("id")
        verified_user = get_user_by_id(user_id)

        if verified_user is None:
            st.session_state.user = None
            st.warning("Your session is invalid. Please login again.")
        else:
            # Always use the current database identity and role.
            st.session_state.user = verified_user

    except (AttributeError, TypeError, ValueError):
        st.session_state.user = None
        st.warning("Invalid session detected. Please login again.")


# --------------------------------------------------
# AUTHENTICATION PAGE
# --------------------------------------------------

def show_auth_page():

    left, right = st.columns([0.9, 1.1], gap="large")

    # ---------- Left brand panel ----------
    with left:

        logo_path = ASSETS_DIR / "bdu_logo.png"
        campus_path = ASSETS_DIR / "bdu_campus.jpg"

        if logo_path.exists():
            logo_html = (
                f'<img class="logo" src="{image_to_data_uri(logo_path)}" '
                f'alt="BDU logo">'
            )
        else:
            logo_html = '<div style="font-size:80px;">🎓</div>'

        if campus_path.exists():
            campus_html = (
                f'<img class="campus" '
                f'src="{image_to_data_uri(campus_path)}" alt="BDU campus">'
            )
        else:
            campus_html = ""

        st.markdown(
            f"""
            <div class="auth-brand-panel">
                {logo_html}
                <h1>Bharathidasan<br>University</h1>
                <div class="tagline">Learn · Grow · Excel</div>
                {campus_html}
            </div>
            """,
            unsafe_allow_html=True
        )

    # ---------- Right form panel ----------
    with right:

        st.markdown(
            '<div class="auth-title">🎓 University Companion</div>',
            unsafe_allow_html=True
        )

        st.markdown(
            '<div class="auth-subtitle">An Auto-Updating RAG Chatbot for Bharathidasan University</div>',
            unsafe_allow_html=True
        )

        with st.container(border=True):

            if st.session_state.auth_mode == "login":

                st.markdown(
                    '<div class="auth-card-title">Login to Your Account</div>'
                    '<div class="auth-card-sub">'
                    'Access your personalized AI assistant</div>',
                    unsafe_allow_html=True
                )

                with st.form("login_form", clear_on_submit=False):
                    login_email = st.text_input(
                        "Email Address",
                        placeholder="Enter your registered email"
                    )

                    login_password = st.text_input(
                        "Password",
                        type="password",
                        placeholder="Enter your password"
                    )

                    submitted = st.form_submit_button(
                        "Login",
                        use_container_width=True
                    )

                    if submitted:
                        if not login_email.strip() or not login_password:
                            st.warning("Please enter your email and password.")
                        else:
                            user = login_user(login_email, login_password)

                            if user:
                                st.session_state.user = user
                                st.rerun()
                            else:
                                st.error("Invalid email or password.")

                st.divider()
                st.markdown("Don't have an account yet?")

                if st.button("Create a Student Account", use_container_width=True):
                    st.session_state.auth_mode = "register"
                    st.rerun()

            else:

                st.markdown(
                    '<div class="auth-card-title">Create Your Account</div>'
                    '<div class="auth-card-sub">'
                    'Join and start using the chatbot</div>',
                    unsafe_allow_html=True
                )

                with st.form("register_form", clear_on_submit=True):
                    name = st.text_input("Full Name", placeholder="Enter your full name")
                    register_email = st.text_input(
                        "Email Address",
                        placeholder="Enter your email"
                    )
                    department = st.text_input(
                        "Department",
                        placeholder="Enter your department"
                    )
                    password = st.text_input(
                        "Create Password",
                        type="password"
                    )
                    confirm_password = st.text_input(
                        "Confirm Password",
                        type="password"
                    )

                    submitted = st.form_submit_button(
                        "Register",
                        use_container_width=True
                    )

                    if submitted:
                        if password != confirm_password:
                            st.error("Passwords do not match.")

                        elif (
                            register_email.strip().lower()
                            == ADMIN_EMAIL.strip().lower()
                        ):
                            st.error(
                                "This email is reserved for administration."
                            )

                        else:
                            success, message = register_user(
                                name,
                                register_email,
                                department,
                                password
                            )

                            if success:
                                st.success(message)
                                st.session_state.auth_mode = "login"
                                st.rerun()
                            else:
                                st.error(message)

                st.divider()
                st.markdown("Already have an account?")

                if st.button("Back to Login", use_container_width=True):
                    st.session_state.auth_mode = "login"
                    st.rerun()

        st.markdown(
            '<div class="auth-footer">© Bharathidasan University · University Companion</div>',
            unsafe_allow_html=True
        )


# --------------------------------------------------
# APPLICATION ROUTING
# --------------------------------------------------

if st.session_state.user is None:
    show_auth_page()

else:
    user = st.session_state.user
    role = user.get("role")

    if role == "admin":
        show_admin_dashboard(user)

    elif role == "student":
        show_chat_interface(user)

    else:
        st.session_state.user = None
        st.error(
            "Your account role is invalid. Please contact the administrator."
        )
        st.rerun()
