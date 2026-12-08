# CampusFind AI — AI-Powered Campus Lost & Found Platform

A 100% free and open-source multimodal Lost & Found platform built with **Vue 3 + Vite + Tailwind CSS**, **Python FastAPI + LangGraph**, **OpenCLIP (`ViT-B-32`)**, **Gemini 2.5 Flash (Free Tier)**, and **SQLite + ChromaDB**.

## Architecture & Multi-Agent LangGraph Workflow

```text
[Intake Agent] ──► [Matcher Agent] ──► [Verification Agent (HITL)] ──► [Recovery Coordinator]
```

1. **Intake Agent (`backend/app/agents/intake_agent.py`)**
   - Uses **Gemini 2.5 Flash** (with automatic local rule/color fallback if `GEMINI_API_KEY` is unset) to extract `category`, `brand`, `primary_color`, `secondary_color`, `visible_details`, `hidden_verification_facts`, and `ocr_text`.
   - Masks sensitive ID/serial digits (`masked_ocr_text`) and creates a **blurred & watermarked redacted preview** (`/redacted/...`).
   - Encodes a 512-d multimodal embedding via **OpenCLIP ViT-B-32** and indexes into **SQLite + ChromaDB**.
   - Runs **autonomous reverse-matching** against open lost reports and emits claimant alerts.

2. **Matcher Agent (`backend/app/agents/matcher_agent.py`)**
   - Accepts text description, reference photo, or both.
   - Enforces temporal filtering (`found_time >= lost_time - 2 hours`) and campus location proximity scoring.
   - Runs **OpenCLIP cross-modal similarity** (image-to-image or text-to-image) + structured attribute matching (`>= 0.72` match threshold).

3. **Verification Agent (`backend/app/agents/verifier_agent.py`)**
   - Human-in-the-loop (`interrupt_before=["verifier_evaluate"]`).
   - Generates 2–3 targeted security questions from `hidden_verification_facts` not yet mentioned by the claimant.
   - Evaluates answers semantically against stored ground truth; rejects politely without leaking secrets if failed.

4. **Recovery Coordinator Agent (`backend/app/agents/recovery_agent.py`)**
   - Issues a cryptographically random `REC-XXXXXX` Collection Code and scannable QR badge.
   - Sets status to `VERIFIED_FOR_PICKUP` and notifies both Claimant & College Reception.
   - College Reception Portal inspects the **unblurred original photo** and marks physical handover as `HANDED_OVER`.

---

## Project Structure

```text
campus-lost-found/
├── .env.example
├── README.md
├── backend/
│   ├── requirements.txt
│   └── app/
│       ├── main.py
│       ├── config.py
│       ├── db.py
│       ├── models.py
│       ├── seed.py
│       ├── agents/
│       ├── routers/
│       └── services/
└── frontend/
    ├── package.json
    ├── vite.config.js
    └── src/
        ├── App.vue
        ├── api/client.js
        ├── components/
        └── views/
```

---

## Local Setup & Run Commands

### 1. Backend (FastAPI + LangGraph + OpenCLIP)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# Optional: set GEMINI_API_KEY in ..\.env (free key from Google AI Studio)
# Initialize and seed the 10 demo campus items:
python -m app.seed

# Start FastAPI server:
uvicorn app.main:app --reload --port 8000
```

### 2. Frontend (Vue 3 + Vite + Tailwind CSS)

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173` in your browser!
