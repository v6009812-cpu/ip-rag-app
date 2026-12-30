#!/usr/bin/env python3
# coding: utf-8
"""
📄 Literature Intended Purpose Element Extractor - PRODUCTION VERSION

NOTE:
- Do NOT hardcode API keys in code.
- Put OPENAI_API_KEY and IP_APP_PASSCODE in Streamlit Cloud Secrets.
"""

import os
import streamlit as st
import re, json, time, hashlib
import numpy as np
import pandas as pd
from io import BytesIO
from pypdf import PdfReader
from rank_bm25 import BM25Okapi
from sentence_transformers import SentenceTransformer
from openai import OpenAI
from datetime import datetime

# =========================
# Secrets helpers (FIXED)
# =========================
def get_secret(key: str, default=None):
    try:
        if key in st.secrets:
            return str(st.secrets[key])
    except Exception:
        pass
    return os.getenv(key, default)

# Backend credentials (read from secrets/env)
PASSCODE = get_secret("IP_APP_PASSCODE", "123456")
BACKEND_API_KEY = get_secret("OPENAI_API_KEY", None)

# Session State
if "extraction_results" not in st.session_state:
    st.session_state.extraction_results = None
if "pdf_metadata" not in st.session_state:
    st.session_state.pdf_metadata = None
if "sentences_data" not in st.session_state:
    st.session_state.sentences_data = []

st.set_page_config(page_title="IP Extractor", layout="wide")
st.title("📄 Literature Intended Purpose Element Extractor")

# ===== SIDEBAR =====
client = None
use_backend = False
api_status = None

with st.sidebar:
    st.header("🔑 Access Control")
    st.subheader("1️⃣ Select Mode")
    op_mode = st.radio("Access:", ["Use Backend Key (Passcode)", "Use Your Own API Key"])

    st.subheader("2️⃣ Authentication")

    if op_mode == "Use Backend Key (Passcode)":
        pw = st.text_input("Enter Passcode", type="password", placeholder="123456")
        if pw:
            if pw == PASSCODE:
                st.success("✅ Passcode verified")
                use_backend = True

                if not BACKEND_API_KEY:
                    st.error("❌ Backend API key missing. Set OPENAI_API_KEY in Streamlit Cloud Secrets.")
                    api_status = "failed"
                    client = None
                else:
                    api_status = "ready"
                    client = OpenAI(api_key=BACKEND_API_KEY)
            else:
                st.error("❌ Incorrect passcode")
                api_status = "failed"
        else:
            st.warning("⚠️ Enter passcode to proceed")
            api_status = "pending"

    else:
        user_api_key = st.text_input("Paste Your OpenAI API Key", type="password", placeholder="sk-...")
        if user_api_key:
            try:
                client = OpenAI(api_key=user_api_key)
                st.success("✅ API Key is ready")
                api_status = "ready"
            except Exception:
                st.error("❌ Invalid API Key")
                api_status = "failed"
        else:
            st.warning("⚠️ Enter your API key to proceed")
            api_status = "pending"

    st.divider()
    st.subheader("3️⃣ System Configuration")
    st.info("""
**Default Settings:**
- Model: gpt-4o-mini
- Top-K Candidates: 20
- Hybrid Weights: BM25 (50%) + Embedding (50%)
- Max Evidence/Element: 5
- Temperature: 0 (deterministic)

**Rate Limits:**
- Min Interval: 20 seconds
- Max Requests/Hour: 30
- Max Requests/Day: 200
""")

    st.divider()
    st.subheader("4️⃣ Service Status")
    if use_backend and BACKEND_API_KEY:
        st.metric("Backend Key", "✅ Configured")
    else:
        st.metric("Backend Key", "⚠️ Not Active")

# ===== PDF PROCESSING =====
def extract_pdf_metadata(file_bytes: bytes):
    file_hash = hashlib.md5(file_bytes).hexdigest()[:8]
    file_size = len(file_bytes) / 1024
    return {
        "file_hash": file_hash,
        "file_size_kb": round(file_size, 2),
        "upload_time": datetime.now().isoformat()
    }

def pdf_to_text_with_metadata(file_bytes: bytes):
    # FIX: always read from bytes buffer (prevents file pointer issues)
    reader = PdfReader(BytesIO(file_bytes))
    pages_data = []
    for page_num, page in enumerate(reader.pages, start=1):
        page_text = page.extract_text()
        if page_text:
            pages_data.append({"page_num": page_num, "text": page_text})
    return pages_data

def split_into_sentences_with_metadata(pages_data):
    sentences_list = []
    sentence_id = 0
    for page_data in pages_data:
        page_num = page_data["page_num"]
        text = re.sub(r"\s+", " ", page_data["text"])
        sents = re.split(r"(?<=[.!?])\s+", text)
        for sent in sents:
            sent = sent.strip()
            if len(sent) > 30:
                sentence_id += 1
                section = "Main"
                if any(word in sent.lower() for word in ["introduction", "background"]):
                    section = "Introduction"
                elif any(word in sent.lower() for word in ["method", "procedure"]):
                    section = "Methods"
                elif any(word in sent.lower() for word in ["result", "finding"]):
                    section = "Results"
                elif any(word in sent.lower() for word in ["discuss", "conclusion"]):
                    section = "Discussion"

                sentences_list.append({
                    "sid": f"S{sentence_id}",
                    "sentence_id": sentence_id,
                    "page": page_num,
                    "section": section,
                    "text": sent
                })
    return sentences_list

# ===== ELEMENT TASKS =====
ELEMENT_TASKS = {
    "device_identity": {
        "label": "Device Identity",
        "description": "Identify sentences that state the device name and type.",
        "enabled": True
    },
    "measured_variable": {
        "label": "Measured Variable",
        "description": "Identify what the device measures/outputs.",
        "enabled": True
    },
    "study_operator": {
        "label": "Study Operator",
        "description": "Who operates the device in the study.",
        "enabled": False
    },
    "intended_operator": {
        "label": "Intended Operator",
        "description": "Who would operate the device in real-world use.",
        "enabled": True
    },
    "target_population": {
        "label": "Target Population",
        "description": "Study/target population.",
        "enabled": True
    },
    "clinical_purpose": {
        "label": "Clinical Purpose",
        "description": "Why the device is used / intended purpose.",
        "enabled": True
    },
    "operating_principle": {
        "label": "Operating Principle",
        "description": "How the device works.",
        "enabled": False
    },
    "clinical_benefit": {
        "label": "Clinical Benefit",
        "description": "Clinical benefits or advantages.",
        "enabled": False
    }
}

# ===== STEP 1: UPLOAD =====
st.divider()
st.header("📁 Step 1: Upload Literature")

uploaded_file = st.file_uploader("Upload your PDF document", type="pdf", help="PDF files up to 50MB")

sentences_data = []
pdf_metadata = None
file_bytes = None

if uploaded_file:
    # FIX: use bytes once and reuse everywhere
    file_bytes = uploaded_file.getvalue()
    pdf_metadata = extract_pdf_metadata(file_bytes)

    with st.spinner("🔄 Reading PDF and extracting sentences..."):
        pages_data = pdf_to_text_with_metadata(file_bytes)
        sentences_data = split_into_sentences_with_metadata(pages_data)

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("📄 File Hash", pdf_metadata["file_hash"])
    col2.metric("💾 File Size", f"{pdf_metadata['file_size_kb']} KB")
    col3.metric("📑 Total Pages", len(pages_data))
    col4.metric("📝 Total Sentences", len(sentences_data))

    st.success(f"✅ Successfully processed! Indexed {len(sentences_data)} sentences")

    with st.expander("👁️ Preview Sentence Records"):
        if sentences_data:
            preview_df = pd.DataFrame([
                {
                    "Sentence ID": s["sid"],
                    "Page": s["page"],
                    "Section": s["section"],
                    "Text": s["text"][:100] + "..."
                }
                for s in sentences_data[:3]
            ])
            st.dataframe(preview_df, use_container_width=True)
            st.info(f"📍 {sentences_data[0]['sid']} | Page {sentences_data[0]['page']} | {sentences_data[0]['section']}\n\n{sentences_data[0]['text']}")

    st.session_state.sentences_data = sentences_data
    st.session_state.pdf_metadata = pdf_metadata

# ===== STEP 2: SELECT ELEMENTS =====
st.divider()
st.header("🎯 Step 2: Select Extraction Elements")
st.write("Choose which elements you want to extract. At least one element must be selected.")

selected_elements = []
if sentences_data:
    col1, col2 = st.columns(2)
    task_items = list(ELEMENT_TASKS.items())
    mid_point = len(task_items) // 2

    with col1:
        for task_key, task_info in task_items[:mid_point]:
            is_selected = st.checkbox(
                f"✓ {task_info['label']}",
                value=task_info['enabled'],
                help=task_info['description'],
                key=f"elem_{task_key}"
            )
            if is_selected:
                selected_elements.append(task_key)

    with col2:
        for task_key, task_info in task_items[mid_point:]:
            is_selected = st.checkbox(
                f"✓ {task_info['label']}",
                value=task_info['enabled'],
                help=task_info['description'],
                key=f"elem_{task_key}"
            )
            if is_selected:
                selected_elements.append(task_key)

    if selected_elements:
        st.success(f"✅ {len(selected_elements)} element(s) selected for extraction")
    else:
        st.warning("⚠️ Select at least one element to proceed")
else:
    st.info("📤 Upload a PDF first to select elements")

# ===== RETRIEVAL ENGINE =====
@st.cache_resource
def load_embedding_model():
    return SentenceTransformer("all-MiniLM-L6-v2")

@st.cache_data
def prepare_retrieval_system(sentences_list):
    sentence_texts = [s["text"] for s in sentences_list]
    tokenized = [s.lower().split() for s in sentence_texts]
    bm25_instance = BM25Okapi(tokenized)
    model = load_embedding_model()
    sent_emb = model.encode(sentence_texts, normalize_embeddings=True)
    return bm25_instance, sent_emb

def hybrid_retrieve(query, sentences_list, bm25, sent_emb, model, top_k=20):
    bm25_scores = np.array(bm25.get_scores(query.lower().split()))
    query_emb = model.encode([query], normalize_embeddings=True)
    emb_scores = np.dot(sent_emb, query_emb.T).reshape(-1)

    bm25_norm = (bm25_scores - bm25_scores.min()) / (bm25_scores.max() - bm25_scores.min() + 1e-6)
    emb_norm = (emb_scores - emb_scores.min()) / (emb_scores.max() - emb_scores.min() + 1e-6)

    hybrid = 0.5 * bm25_norm + 0.5 * emb_norm
    top_idx = np.argsort(-hybrid)[:top_k]

    results = []
    for rank, idx in enumerate(top_idx, start=1):
        results.append({
            "rank": rank,
            "kid": f"K{rank}",
            "idx": idx,
            "sid": sentences_list[idx]["sid"],
            "page": sentences_list[idx]["page"],
            "section": sentences_list[idx]["section"],
            "text": sentences_list[idx]["text"],
            "bm25_score": float(bm25_scores[idx]),
            "embedding_score": float(emb_scores[idx]),
            "hybrid_score": float(hybrid[idx])
        })
    return results

bm25 = None
sent_embeddings = None
embed_model = None

if sentences_data:
    with st.spinner("⚙️ Preparing retrieval engine..."):
        bm25, sent_embeddings = prepare_retrieval_system(sentences_data)
        embed_model = load_embedding_model()
    st.sidebar.success("✅ Retrieval Engine Ready")

# ===== LLM EXTRACTION =====
SYSTEM_PROMPT = """You are extracting evidence-based information from a scientific paper.

Hard rules:
1) Use ONLY the Candidate Sentences provided.
2) Evidence sentences MUST be copied verbatim (exact text).
3) Select up to 5 evidence sentences.
4) If the paper does NOT explicitly state the required info:
   - element_answer must be exactly: "Not explicitly stated in the document."
   - evidence_subset must be []
5) Return ONLY valid JSON. No extra text.
"""

def build_user_prompt(element_name, element_instruction, candidate_text):
    return f"""Task: {element_name}
Instruction: {element_instruction}

Candidate Sentences:
{candidate_text}

Return JSON exactly in this schema:
{{
  "element_name": "{element_name}",
  "evidence_subset": [{{"kid":"K1","sid":"S1","sentence":"<verbatim from candidates>"}}],
  "element_answer": "<short answer OR Not explicitly stated in the document.>",
  "confidence": "High|Medium|Low",
  "notes": "<optional>"
}}"""

def extract_json_from_model_output(raw_text: str) -> str:
    txt = raw_text.strip()
    if txt.startswith("```"):
        lines = txt.splitlines()[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        txt = "\n".join(lines).strip()
    return txt

def extract_element(element_name, element_instruction, sentences_list, bm25_, sent_embeddings_, embed_model_, candidates_dict, top_k=20):
    hits = hybrid_retrieve(element_instruction, sentences_list, bm25_, sent_embeddings_, embed_model_, top_k=top_k)
    candidates_dict[element_name] = hits

    candidate_lines = [f"- [{hit['kid']}] ({hit['sid']}) P{hit['page']} | {hit['section']} | {hit['text']}" for hit in hits]
    candidate_text = "\n".join(candidate_lines)
    user_prompt = build_user_prompt(element_name, element_instruction, candidate_text)

    if client is None:
        return {
            "element_name": element_name,
            "evidence_subset": [],
            "element_answer": "Error: API Key not configured",
            "confidence": "Low"
        }

    try:
        resp = client.chat.completions.create(
            model="gpt-4o-mini",
            temperature=0,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
        )
        raw = resp.choices[0].message.content or ""
    except Exception as e:
        return {
            "element_name": element_name,
            "evidence_subset": [],
            "element_answer": f"API Error: {str(e)[:100]}",
            "confidence": "Low"
        }

    raw_clean = extract_json_from_model_output(raw)
    try:
        data = json.loads(raw_clean)
    except json.JSONDecodeError:
        return {
            "element_name": element_name,
            "evidence_subset": [],
            "element_answer": "Not explicitly stated in the document.",
            "confidence": "Low"
        }

    def reject(reason):
        return {
            "element_name": element_name,
            "element_answer": "Review required: " + reason,
            "confidence": "Low",
            "evidence_subset": [],
        }

    if not isinstance(data, dict):
        return reject("expected a JSON object.")
    answer = data.get("element_answer")
    if not isinstance(answer, str) or not answer.strip():
        return reject("missing or invalid answer.")
    if "not explicitly stated" in answer.lower():
        return {
            "element_name": element_name,
            "element_answer": "Not explicitly stated in the document.",
            "confidence": "Low",
            "evidence_subset": [],
        }

    if (data.get("element_name") != element_name
            or data.get("confidence") not in ("High", "Medium", "Low")):
        return reject("invalid field name or confidence.")
    evidence = data.get("evidence_subset")
    if not isinstance(evidence, list) or not 1 <= len(evidence) <= 5:
        return reject("expected one to five supporting citations.")

    # Never display a partially verified answer. IDs are local to this ranking.
    sources = {hit["kid"]: hit for hit in hits}
    for item in evidence:
        if not isinstance(item, dict) or not isinstance(item.get("kid"), str):
            return reject("invalid citation format.")
        source = sources.get(item["kid"])
        if (source is None or item.get("sid") != source["sid"]
                or item.get("sentence") != source["text"]):
            return reject("citation does not match the source.")
    return data

# ===== STEP 3: RUN EXTRACTION =====
st.divider()
st.header("🚀 Step 3: Run Extraction")

can_run = (
    uploaded_file is not None
    and len(sentences_data) > 0
    and len(selected_elements) > 0
    and api_status == "ready"
    and bm25 is not None
)

if not can_run:
    reasons = []
    if uploaded_file is None:
        reasons.append("📤 Upload a PDF")
    if len(sentences_data) == 0:
        reasons.append("📝 Valid sentences not found")
    if len(selected_elements) == 0:
        reasons.append("🎯 Select at least one element")
    if api_status != "ready":
        reasons.append("🔑 Complete authentication in sidebar")

    st.warning("⚠️ **Cannot run extraction yet:**\n\n" + "\n".join([f"• {r}" for r in reasons]))
else:
    st.success("✅ All requirements met! Ready to extract.")

    if st.button("🚀 Start Full Analysis", key="start_full_analysis_btn", use_container_width=True):
        results_dict = {}
        candidates_dict = {}

        st.write("### 🔄 Starting extraction pipeline...")
        total_start = time.time()

        progress_bar = st.progress(0)
        status_text = st.empty()

        n = len(selected_elements)

        for i, element_key in enumerate(selected_elements, start=1):
            element_info = ELEMENT_TASKS[element_key]
            element_label = element_info['label']
            element_instruction = element_info['description']

            status_text.text(f"⏳ Running {i}/{n}: {element_label}")

            task_start = time.time()
            result = extract_element(
                element_key,
                element_instruction,
                sentences_data,
                bm25,
                sent_embeddings,
                embed_model,
                candidates_dict
            )
            task_end = time.time()

            result["task_runtime_seconds"] = round(task_end - task_start, 3)
            result["element_label"] = element_label
            results_dict[element_key] = result

            icon = "✅" if result.get("evidence_subset") else "ℹ️"
            with st.expander(f"{icon} {element_label}", expanded=False):
                tab1, tab2, tab3 = st.tabs(["Answer", "Evidence", "Candidates"])

                with tab1:
                    st.write(f"**Answer:** {result.get('element_answer', 'N/A')}")
                    st.write(f"**Confidence:** {result.get('confidence', 'N/A')}")
                    st.write(f"**Runtime:** {result.get('task_runtime_seconds', 0)}s")

                with tab2:
                    evidence_subset = result.get('evidence_subset', [])
                    if evidence_subset:
                        st.dataframe(pd.DataFrame([
                            {"ID": ev.get('kid', ''), "SID": ev.get('sid', ''), "Text": ev.get('sentence', '')[:100]}
                            for ev in evidence_subset
                        ]))
                        st.write("**Full Evidence Sentences:**")
                        for ev in evidence_subset:
                            st.info(f"🔹 {ev.get('kid', '')} ({ev.get('sid', '')}): {ev.get('sentence', '')}")
                    else:
                        st.warning("No evidence found or not explicitly stated.")

                with tab3:
                    candidates = candidates_dict.get(element_key, [])
                    if candidates:
                        st.dataframe(pd.DataFrame([
                            {
                                "Rank": c["rank"],
                                "ID": c["sid"],
                                "Page": c["page"],
                                "Section": c["section"],
                                "BM25": f"{c['bm25_score']:.3f}",
                                "Embedding": f"{c['embedding_score']:.3f}",
                                "Hybrid": f"{c['hybrid_score']:.3f}"
                            }
                            for c in candidates[:10]
                        ]))

            progress_bar.progress(i / n)

        total_runtime = round(time.time() - total_start, 3)
        status_text.text("✅ Extraction complete!")

        st.divider()
        st.header("📊 Summary")
        col1, col2, col3 = st.columns(3)
        col1.metric("⏱️ Total Runtime", f"{total_runtime}s")
        col2.metric("✅ Tasks Completed", n)
        col3.metric("📝 Elements Extracted", len(results_dict))

        st.divider()
        st.header("💾 Step 4: Download Results")

        final_output = {
            "metadata": {
                "file_name": uploaded_file.name,
                "file_hash": pdf_metadata.get("file_hash") if pdf_metadata else None,
                "num_sentences": len(sentences_data),
                "num_elements_extracted": len(selected_elements),
                "total_runtime_seconds": total_runtime,
                "timestamp": datetime.now().isoformat(),
                "model": "gpt-4o-mini",
                "retrieval_config": {
                    "top_k": 20,
                    "hybrid_weights": "BM25: 50%, Embedding: 50%",
                    "temperature": 0
                }
            },
            "extraction_results": {}
        }

        for element_key, result in results_dict.items():
            final_output["extraction_results"][element_key] = {
                "label": result.get("element_label"),
                "answer": result.get("element_answer"),
                "confidence": result.get("confidence"),
                "explicitly_stated": bool(result.get("evidence_subset")),
                "evidence_count": len(result.get("evidence_subset", [])),
                "evidence_sentences": result.get("evidence_subset", []),
                "task_runtime_seconds": result.get("task_runtime_seconds")
            }

        st.subheader("📋 Final Output (JSON)")
        with st.expander("View Full JSON (click to expand)", expanded=False):
            st.json(final_output)

        st.download_button(
            label="📥 Download JSON Report",
            data=json.dumps(final_output, indent=2, ensure_ascii=False),
            file_name=f"IP_Extraction_{int(time.time())}.json",
            mime="application/json",
            use_container_width=True
        )

        st.balloons()
