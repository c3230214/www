import streamlit as st
import streamlit.components.v1 as components
from openai import OpenAI
from docx import Document
from pdf2image import convert_from_bytes
import subprocess
import os
import tempfile
import uuid
import json
from datetime import datetime

st.set_page_config(page_title="Qwen4 AI Chat", page_icon="💬", layout="centered")

# ==========================================
# 1. モーダルポップアップ認証 (@st.dialog)
# ==========================================
AUTH_ID = "kryota"
AUTH_PW = "mattiya100"

if "authenticated" not in st.session_state:
    st.session_state.authenticated = False

@st.dialog("🔒 ログイン認証")
def login_dialog():
    st.write("アプリを利用するにはIDとパスワードを入力してください。")
    with st.form("login_form"):
        uid = st.text_input("ID")
        upw = st.text_input("パスワード", type="password")
        submitted = st.form_submit_button("ログイン", use_container_width=True)
        if submitted:
            if uid == AUTH_ID and upw == AUTH_PW:
                st.session_state.authenticated = True
                st.rerun()
            else:
                st.error("IDまたはパスワードが正しくありません。")

if not st.session_state.authenticated:
    login_dialog()
    st.info("認証が完了していません。下のボタンからログインしてください。")
    if st.button("ログイン画面を開く"):
        login_dialog()
    st.stop()

# ==========================================
# 2. OpenRouter クライアント初期化
# ==========================================
if "OPENROUTER_API_KEY" not in st.secrets:
    st.error("Streamlit Secrets に OPENROUTER_API_KEY が設定されていません。")
    st.stop()

client = OpenAI(
    base_url="https://openrouter.ai/api/v1",
    api_key=st.secrets["OPENROUTER_API_KEY"],
)

BASE_MODEL_ID = "qwen/qwen4-35b-a3b"
SYSTEM_PROMPT = {"role": "system", "content": "あなたは優秀なアシスタントです。ユーザーの要望に応じて分かりやすく丁寧に回答してください。"}

# ==========================================
# 3. サイドバーUIの自然化・Web検索トグル・履歴管理
# ==========================================
st.markdown("""
<style>
    section[data-testid="stSidebar"] button[kind="tertiary"] {
        justify-content: flex-start !important;
        text-align: left !important;
        padding: 0.35rem 0.6rem !important;
        border-radius: 0.5rem !important;
        font-weight: 400 !important;
        width: 100% !important;
    }
    section[data-testid="stSidebar"] button[kind="tertiary"]:hover {
        background-color: rgba(151, 166, 195, 0.15) !important;
    }
</style>
""", unsafe_allow_html=True)

if "sessions" not in st.session_state:
    first_id = str(uuid.uuid4())
    st.session_state.sessions = {
        first_id: {"title": "新しいチャット", "messages": [SYSTEM_PROMPT]}
    }
    st.session_state.current_session_id = first_id

if "generated_files" not in st.session_state:
    st.session_state.generated_files = {}

with st.sidebar:
    if st.button("✏️ 新しいチャット", use_container_width=True):
        new_id = str(uuid.uuid4())
        st.session_state.sessions[new_id] = {"title": "新しいチャット", "messages": [SYSTEM_PROMPT]}
        st.session_state.current_session_id = new_id
        st.rerun()

    st.divider()

    web_search = st.toggle("🌐 Web検索をオンにする", value=False, help="オンにするとOpenRouter経由で最新情報を検索して回答します")

    st.divider()
    st.caption("チャット履歴")

    for sid, sdata in reversed(list(st.session_state.sessions.items())):
        is_current = (sid == st.session_state.current_session_id)
        col_title, col_del = st.columns([0.85, 0.15])
        with col_title:
            title_display = f"**{sdata['title']}**" if is_current else sdata["title"]
            if st.button(title_display, key=f"hist_{sid}", type="tertiary", use_container_width=True):
                st.session_state.current_session_id = sid
                st.rerun()
        with col_del:
            if len(st.session_state.sessions) > 1:
                if st.button("×", key=f"del_{sid}", type="tertiary", help="履歴を削除"):
                    del st.session_state.sessions[sid]
                    if is_current:
                        st.session_state.current_session_id = list(st.session_state.sessions.keys())[-1]
                    st.rerun()

# ブラウザの localStorage へ自動バックアップ
sessions_json = json.dumps(st.session_state.sessions, ensure_ascii=False)
components.html(
    f"<script>localStorage.setItem('qwen_chat_backup', {json.dumps(sessions_json)});</script>",
    height=0,
)

current_session = st.session_state.sessions[st.session_state.current_session_id]
messages = current_session["messages"]

# ==========================================
# 4. メイン画面：チャット表示とスレッド共有機能
# ==========================================
if len(messages) == 1:
    st.title("💬 Qwen4 AI チャット")
    st.caption("質問やドキュメント作成の依頼を入力してください。")

for idx, msg in enumerate(messages):
    if msg["role"] == "system":
        continue
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

        if msg["role"] == "assistant":
            file_key = f"{st.session_state.current_session_id}_{idx}"
            with st.expander("📄 この回答を Word / PDF に出力・プレビュー", expanded=(file_key in st.session_state.generated_files)):
                if st.button("ファイルを生成する", key=f"gen_{file_key}"):
                    with st.spinner("Word作成・PDF変換・画像生成中..."):
                        with tempfile.TemporaryDirectory() as tmpdir:
                            docx_path = os.path.join(tmpdir, "output.docx")
                            pdf_path = os.path.join(tmpdir, "output.pdf")

                            doc = Document()
                            for line in msg["content"].split("\n"):
                                doc.add_paragraph(line)
                            doc.save(docx_path)

                            subprocess.run(
                                ["libreoffice", "--headless", "--convert-to", "pdf", "--outdir", tmpdir, docx_path],
                                check=True
                            )

                            with open(docx_path, "rb") as f:
                                docx_bytes = f.read()
                            with open(pdf_path, "rb") as f:
                                pdf_bytes = f.read()

                            preview_images = convert_from_bytes(pdf_bytes, dpi=150)

                            st.session_state.generated_files[file_key] = {
                                "docx": docx_bytes,
                                "pdf": pdf_bytes,
                                "images": preview_images
                            }
                            st.rerun()

                if file_key in st.session_state.generated_files:
                    files = st.session_state.generated_files[file_key]
                    c1, c2 = st.columns(2)
                    with c1:
                        st.download_button(
                            "📥 Word (.docx)",
                            data=files["docx"],
                            file_name="output.docx",
                            mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                            key=f"dl_docx_{file_key}"
                        )
                    with c2:
                        st.download_button(
                            "📥 PDF (.pdf)",
                            data=files["pdf"],
                            file_name="output.pdf",
                            mime="application/pdf",
                            key=f"dl_pdf_{file_key}"
                        )
                    for i, img in enumerate(files["images"], start=1):
                        st.image(img, caption=f"ページ {i} / {len(files['images'])}", use_container_width=True)

# --- スレッド最下部：やり取り全体のコピー＆Markdown保存 ---
if len(messages) > 1:
    st.divider()
    
    # ユーザーとQwenのやり取りをMarkdown形式に整形
    md_lines = [f"# {current_session['title']}\n"]
    for m in messages:
        if m["role"] == "system":
            continue
        speaker = "👤 **User**" if m["role"] == "user" else "🤖 **Qwen4**"
        md_lines.append(f"### {speaker}\n{m['content']}\n\n---\n")
    full_markdown = "\n".join(md_lines)

    col_dl, col_cp = st.columns([1, 1])
    with col_dl:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M")
        st.download_button(
            label="📥 スレッドをMarkdown保存 (.md)",
            data=full_markdown.encode("utf-8"),
            file_name=f"chat_{timestamp}.md",
            mime="text/markdown",
            use_container_width=True,
        )
    with col_cp:
        with st.popover("📋 スレッド全体をコピー", use_container_width=True):
            st.caption("右上のコピーアイコンをクリックして全文をコピーできます")
            st.code(full_markdown, language="markdown")

# ==========================================
# 5. チャット入力とストリーミング応答
# ==========================================
if prompt := st.chat_input("メッセージを入力..."):
    if len(messages) == 1:
        clean_title = prompt.replace("\n", " ")
        current_session["title"] = clean_title[:16] + ("..." if len(clean_title) > 16 else "")

    messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    active_model = f"{BASE_MODEL_ID}:online" if web_search else BASE_MODEL_ID

    with st.chat_message("assistant"):
        stream = client.chat.completions.create(
            model=active_model,
            messages=messages,
            stream=True,
        )
        response = st.write_stream(stream)
    messages.append({"role": "assistant", "content": response})
    st.rerun()
