"""Giao diện hỏi-đáp Streamlit. Hiển thị câu trả lời + nguồn (streaming)."""
from __future__ import annotations

import requests
import streamlit as st

API = "http://localhost:8000"

st.set_page_config(page_title="PlantIQ", page_icon="🔴")
st.title("🔴 PlantIQ — Trợ lý tri thức nhà máy")

dept = st.sidebar.text_input("Lọc theo phòng ban (tuỳ chọn)", "")
q = st.chat_input("Đặt câu hỏi về quy trình, máy móc, bảo trì...")

if q:
    st.chat_message("user").write(q)
    payload = {"question": q, "department": dept or None}
    with st.chat_message("assistant"):
        box = st.empty()
        text = ""
        try:
            with requests.post(f"{API}/ask/stream", json=payload, stream=True, timeout=180) as r:
                for chunk in r.iter_content(chunk_size=None, decode_unicode=True):
                    text += chunk
                    box.markdown(text + "▌")
            box.markdown(text)
        except Exception as e:
            st.error(f"Lỗi gọi API: {e}")
