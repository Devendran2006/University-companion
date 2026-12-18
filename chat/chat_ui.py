import base64
from pathlib import Path

import streamlit as st

from document_processing.upload_service import (
    get_upload_count,
    save_student_uploads
)

from document_processing.source_preview_service import (
    show_source_preview
)

from chat.chat_history_service import (
    create_conversation,
    save_message,
    get_user_conversations,
    get_conversation_messages
)

from llm.rag_service import generate_rag_answer


ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"


# --------------------------------------------------
# STUDENT UI STYLING
# (Global theme lives in app.py; only page-specific rules here)
# --------------------------------------------------

def apply_student_styles():

    st.markdown("""
    <style>
    .dashboard-card-title {
        color: #0f2a5c;
        font-size: 17px;
        font-weight: 800;
        margin: 4px 0 2px;
        text-align: center;
    }

    .dashboard-card-text {
        color: #64748b;
        font-size: 13px;
        text-align: center;
        margin-bottom: 10px;
    }

    .dashboard-card-icon {
        font-size: 40px;
        text-align: center;
        margin-top: 6px;
    }

    .chat-hero {
        background: linear-gradient(110deg, #dcebff 0%, #eef5ff 100%);
        border: 1px solid #d3e3fa;
        border-radius: 18px;
        padding: 20px 26px;
        margin-bottom: 20px;
        display: flex;
        align-items: center;
        gap: 18px;
    }

    .chat-hero .bot { font-size: 58px; line-height: 1; }

    .chat-hero h3 {
        color: #0f2a5c;
        margin: 0 0 4px;
        font-size: 22px;
        font-weight: 800;
    }

    .chat-hero p { color: #3f5578; margin: 0; font-size: 14px; }

    .step-number {
        display: inline-flex;
        width: 30px;
        height: 30px;
        border-radius: 50%;
        background: #1f6feb;
        color: white;
        font-weight: 800;
        align-items: center;
        justify-content: center;
        margin-bottom: 6px;
    }

    .profile-avatar {
        width: 84px;
        height: 84px;
        border-radius: 50%;
        background: #1f6feb;
        color: white;
        font-size: 36px;
        font-weight: 800;
        display: flex;
        align-items: center;
        justify-content: center;
        margin: 6px auto 8px;
    }

    .history-meta { color: #8091aa; font-size: 12.5px; }
    </style>
    """, unsafe_allow_html=True)


# --------------------------------------------------
# COMMON HELPERS
# --------------------------------------------------

def page_heading(title, subtitle):
    st.markdown(
        f'<div class="page-heading">{title}</div>',
        unsafe_allow_html=True
    )
    st.markdown(
        f'<div class="page-subheading">{subtitle}</div>',
        unsafe_allow_html=True
    )


def sidebar_logo_html():
    logo_path = ASSETS_DIR / "bdu_logo.png"

    if logo_path.exists():
        encoded = base64.b64encode(logo_path.read_bytes()).decode()
        return f'<img src="data:image/png;base64,{encoded}" alt="BDU">'

    return '<div class="sb-emoji">🎓</div>'


def clear_active_chat():
    st.session_state.active_conversation_id = None
    st.session_state.messages = []


def load_conversation(conversation_id, user_id):

    messages = get_conversation_messages(
        conversation_id,
        user_id
    )

    st.session_state.active_conversation_id = conversation_id
    st.session_state.messages = messages
    st.session_state.student_page = "Chat with AI"


def render_sources(sources, key_prefix):

    if not sources:
        return

    with st.expander("📚 View Sources", expanded=False):

        for index, source in enumerate(sources):

            document_name = source.get(
                "document_name",
                "Unknown document"
            )

            page_number = source.get("page_number")

            with st.container(border=True):

                if page_number is not None:
                    st.markdown(
                        f"**📄 {document_name} — Page {page_number}**"
                    )
                else:
                    st.markdown(f"**📄 {document_name}**")

                show_source_preview(
                    source,
                    key_suffix=f"{key_prefix}_{index}"
                )


# --------------------------------------------------
# STUDENT SIDEBAR
# --------------------------------------------------

def render_student_sidebar(user):

    user_id = user["id"]

    with st.sidebar:

        st.markdown(
            f"""
            <div class="sb-brand">
                {sidebar_logo_html()}
                <div class="sb-title">University Companion</div>
                <div class="sb-sub">BHARATHIDASAN UNIVERSITY</div>
            </div>
            """,
            unsafe_allow_html=True
        )

        st.divider()

        pages = [
            ("🏠", "Dashboard"),
            ("📤", "Upload Documents"),
            ("💬", "Chat with AI"),
            ("🕘", "Chat History"),
            ("👤", "Profile")
        ]

        current_page = st.session_state.get(
            "student_page",
            "Dashboard"
        )

        for icon, page in pages:

            if st.button(
                f"{icon}  {page}",
                key=f"student_nav_{page}",
                use_container_width=True,
                type="primary" if page == current_page else "secondary"
            ):
                st.session_state.student_page = page
                st.rerun()

        st.divider()

        if st.button(
            "➕  New Chat",
            key="sidebar_new_chat",
            use_container_width=True
        ):
            clear_active_chat()
            st.session_state.student_page = "Chat with AI"
            st.rerun()

        st.divider()

        display_name = user.get("name", "Student")
        initial = (display_name[:1] or "S").upper()

        st.markdown(
            f"""
            <div class="sb-user">
                <div class="sb-avatar">{initial}</div>
                <div>
                    <div class="sb-name">{display_name}</div>
                    <div class="sb-mail">{user.get("email", "")}</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True
        )

        if st.button(
            "↪ Logout",
            key="student_logout",
            use_container_width=True
        ):
            st.session_state.user = None
            st.session_state.messages = []
            st.session_state.active_conversation_id = None
            st.session_state.active_user_id = None
            st.session_state.student_page = "Dashboard"
            st.rerun()


# --------------------------------------------------
# DASHBOARD PAGE
# --------------------------------------------------

def show_student_dashboard(user):

    user_id = user["id"]

    st.markdown(
        f"""
        <div class="welcome-banner">
            <div>
                <h2>Welcome Back, {user.get('name', 'Student')}!</h2>
                <p>Your AI assistant for Bharathidasan University
                information. Ask questions, explore university documents
                and get source-backed answers.</p>
            </div>
            <div class="banner-bot">
                <div class="bubble">Ask me anything!</div>
                <div class="bot">🤖</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True
    )

    try:
        upload_count = get_upload_count(user_id)
    except Exception:
        upload_count = 0

    try:
        conversations = get_user_conversations(user_id)
    except Exception:
        conversations = []

    col1, col2, col3 = st.columns(3)

    with col1:
        with st.container(border=True):
            st.markdown(
                '<div class="dashboard-card-icon">☁️</div>'
                '<div class="dashboard-card-title">Upload Documents</div>'
                '<div class="dashboard-card-text">Share useful university '
                'resources<br>'
                f'{upload_count}/5 personal uploads used.</div>',
                unsafe_allow_html=True
            )
            if st.button(
                "Open Uploads →",
                key="dashboard_upload",
                use_container_width=True
            ):
                st.session_state.student_page = "Upload Documents"
                st.rerun()

    with col2:
        with st.container(border=True):
            st.markdown(
                '<div class="dashboard-card-icon">💬</div>'
                '<div class="dashboard-card-title">Start Chatting</div>'
                '<div class="dashboard-card-text">Ask questions about BDU<br>'
                'Get answers based on approved documents.</div>',
                unsafe_allow_html=True
            )
            if st.button(
                "Start Chatting →",
                key="dashboard_chat",
                use_container_width=True
            ):
                st.session_state.student_page = "Chat with AI"
                st.rerun()

    with col3:
        with st.container(border=True):
            st.markdown(
                '<div class="dashboard-card-icon">🕘</div>'
                '<div class="dashboard-card-title">View History</div>'
                '<div class="dashboard-card-text">Continue previous '
                'conversations<br>'
                f'{len(conversations)} saved conversations.</div>',
                unsafe_allow_html=True
            )
            if st.button(
                "View History →",
                key="dashboard_history",
                use_container_width=True
            ):
                st.session_state.student_page = "Chat History"
                st.rerun()

    st.markdown("### How University Companion works")

    info1, info2, info3 = st.columns(3)

    with info1:
        with st.container(border=True):
            st.markdown('<span class="step-number">1</span>',
                        unsafe_allow_html=True)
            st.markdown("**Ask**")
            st.caption("Enter your university-related question.")

    with info2:
        with st.container(border=True):
            st.markdown('<span class="step-number">2</span>',
                        unsafe_allow_html=True)
            st.markdown("**Retrieve**")
            st.caption("The assistant searches approved BDU documents.")

    with info3:
        with st.container(border=True):
            st.markdown('<span class="step-number">3</span>',
                        unsafe_allow_html=True)
            st.markdown("**Learn**")
            st.caption("Read the answer and verify its document sources.")


# --------------------------------------------------
# UPLOAD PAGE
# --------------------------------------------------

def show_upload_page(user):

    user_id = user["id"]

    page_heading(
        "☁️ Upload Your Documents",
        "Share BDU related files. (Max 5 files per user)"
    )

    current_count = get_upload_count(user_id)
    remaining = max(0, 5 - current_count)

    col1, col2 = st.columns(2)

    with col1:
        st.metric("Uploaded files", f"{current_count}/5")

    with col2:
        st.metric("Remaining uploads", remaining)

    st.info(
        "Student uploads are submitted for admin review. "
        "Only approved documents can become searchable by other students."
    )

    if remaining <= 0:
        st.warning("You have reached the maximum limit of 5 uploaded files.")
        return

    up1, up2, up3 = st.columns(3)

    with up1:
        with st.container(border=True):

            st.markdown("#### 📄 Documents")
            st.caption("PDF, DOCX, XLSX, TXT")
            files = st.file_uploader(
                "Choose documents",
                type=["pdf", "docx", "txt", "xlsx"],
                accept_multiple_files=True,
                key="student_documents_page"
            )

    with up2:
        with st.container(border=True):

            st.markdown("#### 🖼️ Photos")
            st.caption("JPG, PNG")
            photos = st.file_uploader(
                "Choose images",
                type=["png", "jpg", "jpeg"],
                accept_multiple_files=True,
                key="student_photos_page"
            )

    with up3:
        with st.container(border=True):

            st.markdown("#### 📷 Camera")
            st.caption("Capture Document")
            camera_image = st.camera_input(
                "Capture a document or university notice",
                key="student_camera_page"
            )

    selected_files = list(files or []) + list(photos or [])

    if camera_image is not None:
        selected_files.append(camera_image)

    if selected_files:
        st.caption(
            f"Selected: {len(selected_files)} file(s). "
            f"Available upload slots: {remaining}."
        )

    if st.button(
        "Submit for Admin Review",
        type="primary",
        use_container_width=True,
        disabled=not selected_files
    ):

        if len(selected_files) > remaining:
            st.error(
                f"You can upload only {remaining} more file(s)."
            )
            return

        try:
            success, messages = save_student_uploads(
                user_id,
                selected_files
            )

            for message in messages:
                if "Uploaded for admin review" in message:
                    st.success(message)
                else:
                    st.warning(message)

            if success:
                st.rerun()

        except Exception:
            st.error("Upload failed. Please try again.")


# --------------------------------------------------
# CHAT PAGE
# --------------------------------------------------

def show_chat_page(user):

    user_id = user["id"]

    st.markdown(
        """
        <div class="chat-hero">
            <div class="bot">🤖</div>
            <div>
                <h3>Chat with University Companion</h3>
                <p>Ask anything about Bharathidasan University — syllabus,
                examinations, regulations, notices and academic
                information.</p>
            </div>
        </div>
        """,
        unsafe_allow_html=True
    )

    for message_index, message in enumerate(
        st.session_state.messages
    ):

        with st.chat_message(message["role"]):

            st.markdown(message["content"])

            if message["role"] == "assistant":
                render_sources(
                    message.get("sources", []),
                    key_prefix=f"history_{message_index}"
                )

    with st.popover("📎 Attach files", use_container_width=False):

        st.markdown("**Add documents or photos**")

        current_count = get_upload_count(user_id)
        remaining = max(0, 5 - current_count)

        st.caption(f"Uploads used: {current_count}/5")

        files = st.file_uploader(
            "Files",
            type=["pdf", "docx", "txt", "xlsx"],
            accept_multiple_files=True,
            disabled=remaining <= 0,
            key="chat_attach_files"
        )

        photos = st.file_uploader(
            "Photos",
            type=["png", "jpg", "jpeg"],
            accept_multiple_files=True,
            disabled=remaining <= 0,
            key="chat_attach_photos"
        )

        camera_image = st.camera_input(
            "Camera",
            disabled=remaining <= 0,
            key="chat_attach_camera"
        )

        if st.button(
            "Submit for Admin Review",
            key="chat_submit_upload",
            disabled=remaining <= 0,
            use_container_width=True
        ):

            selected_files = list(files or []) + list(photos or [])

            if camera_image is not None:
                selected_files.append(camera_image)

            if not selected_files:
                st.warning("Please select at least one file.")

            elif len(selected_files) > remaining:
                st.error(f"You can upload only {remaining} more file(s).")

            else:
                success, messages = save_student_uploads(
                    user_id,
                    selected_files
                )

                for message in messages:
                    if "Uploaded for admin review" in message:
                        st.success(message)
                    else:
                        st.warning(message)

                if success:
                    st.rerun()

    prompt = st.chat_input("Type your question here...")

    if prompt:

        try:
            conversation_id = (
                st.session_state.active_conversation_id
            )

            if conversation_id is None:
                conversation_id = create_conversation(
                    user_id=user_id
                )
                st.session_state.active_conversation_id = conversation_id

            save_message(
                conversation_id=conversation_id,
                user_id=user_id,
                role="user",
                content=prompt
            )

            st.session_state.messages.append({
                "role": "user",
                "content": prompt
            })

            with st.chat_message("user"):
                st.markdown(prompt)

            with st.chat_message("assistant"):

                with st.spinner(
                    "Searching BDU documents and generating answer..."
                ):

                    try:
                        result = generate_rag_answer(
                            question=prompt,
                            top_k=3
                        )

                        response = result["answer"]
                        sources = result.get("sources", [])

                    except Exception as error:
                        print("RAG ERROR:", error)

                        response = (
                            "Sorry, the answer could not be generated "
                            "right now. Please try again later."
                        )

                        sources = []

                        st.error(
                            "The document retrieval or AI service "
                            "is temporarily unavailable."
                        )

                st.markdown(response)

                render_sources(
                    sources,
                    key_prefix=(
                        f"live_{conversation_id}_"
                        f"{len(st.session_state.messages)}"
                    )
                )

            save_message(
                conversation_id=conversation_id,
                user_id=user_id,
                role="assistant",
                content=response,
                sources=sources
            )

            st.session_state.messages.append({
                "role": "assistant",
                "content": response,
                "sources": sources
            })

        except Exception as error:
            print("CHAT ERROR:", error)
            st.error(
                "Unable to save this conversation. "
                "Please check the terminal."
            )


# --------------------------------------------------
# CHAT HISTORY PAGE
# --------------------------------------------------

def show_history_page(user):

    user_id = user["id"]

    page_heading(
        "🕘 Your Chat History",
        "View your previous conversations"
    )

    conversations = get_user_conversations(user_id)

    if not conversations:
        st.info("You have no previous conversations yet.")
        return

    for conversation in conversations:

        conversation_id = conversation["id"]
        title = conversation["title"]

        messages = get_conversation_messages(
            conversation_id,
            user_id
        )

        preview = "No messages yet."

        if messages:
            preview = messages[-1].get("content", "")
            if len(preview) > 110:
                preview = preview[:110] + "..."

        with st.container(border=True):

            info_col, action_col = st.columns([5, 1])

            with info_col:
                st.markdown(f"**💬 {title}**")
                st.markdown(
                    f'<div class="history-meta">{len(messages)} message(s)'
                    f'</div>',
                    unsafe_allow_html=True
                )
                st.write(preview)

            with action_col:
                if st.button(
                    "Open ›",
                    key=f"open_history_{conversation_id}",
                    use_container_width=True
                ):
                    load_conversation(
                        conversation_id,
                        user_id
                    )
                    st.rerun()


# --------------------------------------------------
# PROFILE PAGE
# --------------------------------------------------

def show_profile_page(user):

    page_heading(
        "Student Profile",
        "Your registered University Companion account details."
    )

    display_name = user.get("name", "Student")
    initial = (display_name[:1] or "S").upper()

    with st.container(border=True):

        st.markdown(
            f'<div class="profile-avatar">{initial}</div>',
            unsafe_allow_html=True
        )

        st.markdown(
            f"<h3 style='text-align:center;color:#0f2a5c;'>"
            f"{display_name}</h3>",
            unsafe_allow_html=True
        )

        st.divider()

        st.write("**Full Name**")
        st.write(user.get("name", "Not available"))

        st.write("**Email Address**")
        st.write(user.get("email", "Not available"))

        st.write("**Department**")
        st.write(user.get("department", "Not available"))

        st.write("**Account Role**")
        st.write(user.get("role", "student").title())


# --------------------------------------------------
# MAIN STUDENT APPLICATION
# --------------------------------------------------

def show_chat_interface(user):

    if not isinstance(user, dict) or not user.get("id"):
        st.error("Invalid student session.")
        return

    user_id = user["id"]

    # Reset chat state when a different student signs in.
    if st.session_state.get("active_user_id") != user_id:

        st.session_state.active_user_id = user_id
        st.session_state.active_conversation_id = None
        st.session_state.messages = []
        st.session_state.student_page = "Dashboard"

    if "messages" not in st.session_state:
        st.session_state.messages = []

    if "active_conversation_id" not in st.session_state:
        st.session_state.active_conversation_id = None

    if "student_page" not in st.session_state:
        st.session_state.student_page = "Dashboard"

    apply_student_styles()
    render_student_sidebar(user)

    current_page = st.session_state.student_page

    if current_page == "Dashboard":
        show_student_dashboard(user)

    elif current_page == "Upload Documents":
        show_upload_page(user)

    elif current_page == "Chat with AI":
        show_chat_page(user)

    elif current_page == "Chat History":
        show_history_page(user)

    elif current_page == "Profile":
        show_profile_page(user)

    else:
        st.session_state.student_page = "Dashboard"
        st.rerun()
