import streamlit as st
import streamlit.components.v1 as components
from openai import OpenAI
from docx import Document
from pdf2image import convert_from_bytes
import subprocess
import os
import tempfile
import uuid

st.set_page_config(page_title="Qwen4 & LibreOffice App", layout="centered")

# ==========================================
# 1. ブラウザのポップアップを使った簡易認証（修正版）
# ==========================================
AUTH_ID = "kryota"
AUTH_PW = "mattiya100"

if "authenticated" not in st.session_state:
    st.session_state.authenticated = False

# クエリパラメータから認証情報を確認（一致したらそのまま認証済みにしてパラメータを消す）
if not st.session_state.authenticated:
    qid = st.query_params.get("auth_id", "")
    qpw = st.query_params.get("auth_pw", "")
    if qid == AUTH_ID and qpw == AUTH_PW:
        st.session_state.authenticated = True
        st.query_params.clear()

# 未認証の場合のみポップアップを表示して処理を止める
if not st.session_state.authenticated:
    st.info("ブラウザのポップアップでIDとパスワードを入力してください。")
    components.html(
        """
        <script>
        (function() {
            // iframe内のコンポーネントからアプリ本体のwindowを取得
            const appWin = window.parent;
            const url = new URL(appWin.location.href);

            if (url.searchParams.get("auth_tried") === "1") {
                alert("IDまたはパスワードが違います。下の「認証ポップアップを再表示」を押してください。");
                return;
            }

            const uid = prompt("IDを入力してください:");
            if (uid === null) return;
            const upw = prompt("パスワードを入力してください:");
            if (upw === null) return;

            url.searchParams.set("auth_id", uid);
            url.searchParams.set("auth_pw", upw);
            url.searchParams.set("auth_tried", "1");
            appWin.location.href = url.toString();
        })();
        </script>
        """,
        height=0,
    )
    if st.button("認証ポップアップを再表示"):
        st.query_params.clear()
        st.rerun()
    st.stop()

# ==========================================
# 2. OpenRouter クライアント初期化 (Secretsのみ)
# ==========================================
if "OPENROUTER_API_KEY" not in st.secrets:
    st.error("Streamlit Secrets に OPENROUTER_API_KEY が設定されていません。")
    st.stop()

client = OpenAI(
    base_url="https://openrouter.ai/api/v1",
    api_key=st.secrets["OPENROUTER_API_KEY"],
)

MODEL_ID = "qwen/qwen4-35b-a3b"
SYSTEM_PROMPT = {"role": "system", "content": "あなたは優秀なアシスタントです。ユーザーの要望に応じて文章や構成案を作成してください。"}

# ==========================================
# 3. 複数チャットセッションの管理とサイドバー履歴
# ==========================================
if "sessions" not in st.session_state:
    first_id = str(uuid.uuid4())
    st.session_state.sessions = {
        first_id: {"title": "新しいチャット", "messages": [SYSTEM_PROMPT]}
    }
    st.session_state.current_session_id = first_id

if "generated_files" not in st.session_state:
    st.session_state.generated_files = None

with st.sidebar:
    st.header("💬 チャット履歴")
    if st.button("＋ 新しいチャット", use_container_width=True):
        new_id = str(uuid.uuid4())
        st.session_state.sessions[new_id] = {"title": "新しいチャット", "messages": [SYSTEM_PROMPT]}
        st.session_state.current_session_id = new_id
        st.session_state.generated_files = None
        st.rerun()

    st.divider()
    for sid, sdata in reversed(list(st.session_state.sessions.items())):
        is_current = (sid == st.session_state.current_session_id)
        label = f"▶ {sdata['title']}" if is_current else sdata["title"]
        if st.button(label, key=f"hist_{sid}", use_container_width=True):
            st.session_state.current_session_id = sid
            st.session_state.generated_files = None
            st.rerun()

current_session = st.session_state.sessions[st.session_state.current_session_id]
messages = current_session["messages"]

# ==========================================
# 4. メイン画面：チャット表示と実行
# ==========================================
st.title("Qwen4-35B-A3B チャット & ファイル作成")

for msg in messages:
    if msg["role"] != "system":
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

if prompt := st.chat_input("メッセージを入力（例：企画書の骨子を作って）"):
    if len(messages) == 1:
        current_session["title"] = prompt[:18] + ("..." if len(prompt) > 18 else "")

    messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        stream = client.chat.completions.create(
            model=MODEL_ID,
            messages=messages,
            stream=True,
        )
        response = st.write_stream(stream)
    messages.append({"role": "assistant", "content": response})
    st.session_state.generated_files = None
    st.rerun()

# ==========================================
# 5. Word / PDF 変換 & 画像プレビュー
# ==========================================
st.divider()
st.subheader("📄 直近のAI回答をファイル出力・プレビュー")

assistant_msgs = [m["content"] for m in messages if m["role"] == "assistant"]
if assistant_msgs:
    latest_text = assistant_msgs[-1]
    if st.button("Word (.docx) と PDF (.pdf) を生成"):
        with st.spinner("Word作成・PDF変換・プレビュー画像を生成中..."):
            with tempfile.TemporaryDirectory() as tmpdir:
                docx_path = os.path.join(tmpdir, "output.docx")
                pdf_path = os.path.join(tmpdir, "output.pdf")

                doc = Document()
                doc.add_heading("AI 生成ドキュメント", level=1)
                for line in latest_text.split("\n"):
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

                st.session_state.generated_files = {
                    "docx": docx_bytes,
                    "pdf": pdf_bytes,
                    "images": preview_images
                }

    if st.session_state.generated_files:
        files = st.session_state.generated_files
        col1, col2 = st.columns(2)
        with col1:
            st.download_button(
                label="📥 Wordをダウンロード (.docx)",
                data=files["docx"],
                file_name="output.docx",
                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            )
        with col2:
            st.download_button(
                label="📥 PDFをダウンロード (.pdf)",
                data=files["pdf"],
                file_name="output.pdf",
                mime="application/pdf"
            )

        st.markdown("### 🖼️ プレビュー")
        for i, img in enumerate(files["images"], start=1):
            st.image(img, caption=f"ページ {i} / {len(files['images'])}", use_container_width=True)
else:
    st.caption("チャットでAIと会話すると、ここにファイル出力ボタンが表示されます。")
