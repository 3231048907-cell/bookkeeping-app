import hmac
import json
import os
from datetime import date, datetime
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv
from google import genai
from google.genai import types


load_dotenv()

APP_DIR = Path(__file__).parent
DATA_DIR = APP_DIR / "data"
DATA_FILE = DATA_DIR / "records.json"
DATA_DIR.mkdir(exist_ok=True)


def load_records():
    if not DATA_FILE.exists():
        return []
    try:
        return json.loads(DATA_FILE.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return []


def save_records(records):
    DATA_FILE.write_text(
        json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def get_config(name, default=""):
    try:
        cloud_value = st.secrets.get(name, "")
    except Exception:
        cloud_value = ""
    return str(cloud_value or os.getenv(name, default)).strip()


def parse_json(text):
    cleaned = text.strip().replace("```json", "").replace("```", "").strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start >= 0 and end > start:
        cleaned = cleaned[start : end + 1]
    return json.loads(cleaned)


def transcribe_voice(audio_file):
    api_key = get_config("GEMINI_API_KEY")
    model = get_config("GEMINI_MODEL", "gemini-3.5-flash-lite")
    if not api_key:
        raise RuntimeError("云端还没有配置 GEMINI_API_KEY")

    prompt = """请把这段语音转换成中文文字，并提取记账信息。
只返回 JSON，不要添加解释：
{
  "type": "expense 或 income",
  "amount": 数字,
  "category": "餐饮/交通/购物/住房/娱乐/医疗/工资/其他",
  "date": "YYYY-MM-DD",
  "note": "简短备注"
}
如果没有听清金额，amount 返回 0；如果没有明确日期，使用今天。
"""

    client = genai.Client(api_key=api_key)
    audio_part = types.Part.from_bytes(
        data=audio_file.getvalue(), mime_type=audio_file.type or "audio/wav"
    )
    response = client.models.generate_content(
        model=model, contents=[prompt, audio_part]
    )
    return parse_json(response.text or "")


def save_voice_record(voice_record):
    normalized = {
        "id": datetime.now().isoformat(timespec="seconds"),
        "type": "收入" if voice_record.get("type") == "income" else "支出",
        "amount": round(float(voice_record.get("amount", 0)), 2),
        "category": voice_record.get("category", "其他"),
        "date": voice_record.get("date", date.today().isoformat()),
        "note": voice_record.get("note", ""),
    }
    if normalized["amount"] <= 0:
        raise ValueError("识别出的金额无效")
    st.session_state.records.insert(0, normalized)
    save_records(st.session_state.records)


st.set_page_config(page_title="我的记账本", page_icon="💰", layout="centered")

app_password = get_config("APP_PASSWORD")
if "authenticated" not in st.session_state:
    st.session_state.authenticated = not bool(app_password)

if app_password and not st.session_state.authenticated:
    st.title("🔒 我的记账本")
    entered_password = st.text_input("访问密码", type="password")
    if st.button("进入", type="primary", use_container_width=True):
        if hmac.compare_digest(entered_password, app_password):
            st.session_state.authenticated = True
            st.rerun()
        else:
            st.error("密码不正确。")
    st.stop()

if "records" not in st.session_state:
    st.session_state.records = load_records()

st.title("💰 我的记账本")
st.caption("说一句话，确认后就能完成记账。")

st.subheader("🎙️ 语音记账")
st.caption("例如：今天午饭花了 35 元。")
audio = st.audio_input("点击录音")
if audio is not None and st.button("识别这段语音", type="primary", use_container_width=True):
    try:
        st.session_state.voice_record = transcribe_voice(audio)
        st.success("识别完成，请确认下面的信息。")
    except Exception as exc:
        st.error(f"语音识别失败：{exc}")

voice_record = st.session_state.get("voice_record")
if voice_record:
    st.write(
        f"**{('收入' if voice_record.get('type') == 'income' else '支出')}**  "
        f"¥ {voice_record.get('amount', 0)}  ·  "
        f"{voice_record.get('category', '其他')}  ·  "
        f"{voice_record.get('note', '')}"
    )
    confirm_col, cancel_col = st.columns(2)
    with confirm_col:
        if st.button("确认保存", type="primary", use_container_width=True):
            try:
                save_voice_record(voice_record)
                st.session_state.pop("voice_record")
                st.success("已保存")
                st.rerun()
            except Exception as exc:
                st.error(f"保存失败：{exc}")
    with cancel_col:
        if st.button("取消", use_container_width=True):
            st.session_state.pop("voice_record")
            st.rerun()

with st.expander("✍️ 手动记一笔"):
    record_type = st.radio("类型", ["支出", "收入"], horizontal=True)
    amount = st.number_input("金额", min_value=0.0, step=1.0, format="%.2f")
    category = st.selectbox(
        "分类", ["餐饮", "交通", "购物", "住房", "娱乐", "医疗", "工资", "其他"]
    )
    record_date = st.date_input("日期", value=date.today())
    note = st.text_input("备注", placeholder="例如：午饭、打车、工资")
    if st.button("保存手动记录", use_container_width=True):
        if amount <= 0:
            st.warning("请输入大于 0 的金额。")
        else:
            record = {
                "id": datetime.now().isoformat(timespec="seconds"),
                "type": record_type,
                "amount": round(float(amount), 2),
                "category": category,
                "date": record_date.isoformat(),
                "note": note,
            }
            st.session_state.records.insert(0, record)
            save_records(st.session_state.records)
            st.success("已保存")

records = st.session_state.records
today_month = date.today().strftime("%Y-%m")
month_records = [item for item in records if item.get("date", "").startswith(today_month)]
income = sum(item["amount"] for item in month_records if item["type"] == "收入")
expense = sum(item["amount"] for item in month_records if item["type"] == "支出")

st.subheader("本月概览")
col1, col2, col3 = st.columns(3)
col1.metric("收入", f"¥ {income:.2f}")
col2.metric("支出", f"¥ {expense:.2f}")
col3.metric("结余", f"¥ {income - expense:.2f}")

st.subheader("最近记录")
if records:
    for item in records[:20]:
        sign = "+" if item["type"] == "收入" else "-"
        st.write(
            f"**{sign} ¥ {item['amount']:.2f}**  ·  {item['category']}  ·  "
            f"{item.get('note', '')}  ·  {item['date']}"
        )
else:
    st.info("还没有记录。先试试上面的语音记账。")

st.caption("个人测试版。数据保存在 data/records.json 中。")
