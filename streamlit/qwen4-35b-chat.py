import streamlit as st
from openai import OpenAI
from docx import Document
import subprocess
import os
import tempfile

st.set_page_config(page_title="Qwen4 & LibreOffice App", layout="centered")
st.title("Qwen4-35B-A3B チャット & ファイル作成")

# OpenRouter クライアントの初期化（Secrets または画面入力から取得）
api_key = st.secrets.get("OPENROUTER_API_KEY", "") or st.sidebar.text_input("OpenRouter API Key", type="password")

if not api_key:
    st.warning("サイドバーまたは Streamlit Secrets に OPENROUTER_API_KEY を設定してください。")
    st.stop()

client = OpenAI(
    base_url="https://openrouter.ai",
    api_key=api_key,
)

MODEL_ID = "qwen/qwen4-35b-a3b"

# --- チャット履歴の初期化 ---
if "messages" not in st.session_state:
    st.session_state.messages = [
        {"role": "system", "content": "あなたは優秀なアシスタントです。ユーザーの要望に応じて文章や構成案を作成してください。"}
    ]

# --- 過去のメッセージ表示 ---
for msg in st.session_state.messages:
    if msg["role"] != "system":
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

# --- ユーザー入力とLLM応答 ---
if prompt := st.chat_input("メッセージを入力（例：企画書の骨子を作って）"):
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        stream = client.chat.completions.create(
            model=MODEL_ID,
            messages=st.session_state.messages,
            stream=True,
        )
        response = st.write_stream(stream)
    st.session_state.messages.append({"role": "assistant", "content": response})

# --- 直近のAI回答をWord & ヘッドレスLibreOfficeでPDF化 ---
st.divider()
st.subheader("📄 直近のAI回答をファイル出力")

assistant_msgs = [m["content"] for m in st.session_state.messages if m["role"] == "assistant"]
if assistant_msgs:
    latest_text = assistant_msgs[-1]
    if st.button("Word (.docx) と PDF (.pdf) を生成"):
        with st.spinner("PythonでWord作成 & LibreOfficeでPDF変換中..."):
            with tempfile.TemporaryDirectory() as tmpdir:
                docx_path = os.path.join(tmpdir, "output.docx")
                pdf_path = os.path.join(tmpdir, "output.pdf")

                # 1. Python (python-docx) で Word ファイル作成
                doc = Document()
                doc.add_heading("AI 生成ドキュメント", level=1)
                for line in latest_text.split("\n"):
                    doc.add_paragraph(line)
                doc.save(docx_path)

                # 2. ヘッドレス LibreOffice で PDF に変換
                subprocess.run(
                    ["libreoffice", "--headless", "--convert-to", "pdf", "--outdir", tmpdir, docx_path],
                    check=True
                )

                # バイトデータとして読み込み
                with open(docx_path, "rb") as f:
                    docx_bytes = f.read()
                with open(pdf_path, "rb") as f:
                    pdf_bytes = f.read()

                col1, col2 = st.columns(2)
                with col1:
                    st.download_button(
                        label="📥 Wordをダウンロード (.docx)",
                        data=docx_bytes,
                        file_name="output.docx",
                        mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                    )
                with col2:
                    st.download_button(
                        label="📥 PDFをダウンロード (.pdf)",
                        data=pdf_bytes,
                        file_name="output.pdf",
                        mime="application/pdf"
                    )
else:
    st.caption("チャットでAIと会話すると、ここにファイル出力ボタンが表示されます。")
