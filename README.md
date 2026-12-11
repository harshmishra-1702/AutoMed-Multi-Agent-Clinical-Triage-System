# AutoMed — Multi-Agent Clinical Triage System

**Live Demo:** [https://automed-ag2.onrender.com](https://automed-ag2.onrender.com) *(Replace with your Render URL — note that free-tier instances may take ~30–50 seconds to wake up on the first request.)*

AutoMed is a multi-agent clinical triage web application built with **AG2 (AutoGen)**, **Groq**, **FastAPI**, and vanilla **HTML/CSS/JS**. Tailored for Indian clinical contexts, it coordinates four specialized AI agents with live regulatory drug data and peer-reviewed medical literature to produce structured triage reports.

---

## System Workflow

```mermaid
flowchart TD
    U[User enters symptoms & medications] --> UI[HTML/CSS/JS Frontend]
    UI -->|POST /api/consult| API[FastAPI Backend - server.py]
    API --> GC[AG2 GroupChat Manager]

    GC --> A1[1. Patient Intake Agent<br/>openai/gpt-oss-20b]
    A1 -->|Structured intake note| A2[2. Symptom Analyzer Agent<br/>openai/gpt-oss-120b]
    A2 -->|Possible causes & red flags| A3[3. Pharmacy Agent<br/>openai/gpt-oss-120b]

    A3 -->|Tool Call| T1[Indian Brand Resolver +<br/>OpenFDA Drug Label API]
    T1 -->|FDA warnings & dosage| A3

    A3 -->|Medication safety summary| A4[4. Consultation Advisor Agent<br/>openai/gpt-oss-120b]
    A4 -->|Tool Call| T2[PubMed E-utilities API]
    T2 -->|Peer-reviewed citations| A4

    A4 -->|Final Markdown Triage Report + Full Trace| API
    API -->|JSON Response| UI
```

---

## How the System Works

When a user submits their symptoms, duration, and current medications (including Indian brand names or home remedies), the backend triggers a deterministic 4-agent pipeline:

1. **Patient Intake Agent** (`openai/gpt-oss-20b`)
   - Parses raw, unstructured user text into a clean clinical intake note covering primary symptoms, duration, current medications, and home remedies (e.g., *haldi doodh*, *kadha*).
2. **Symptom Analyzer Agent** (`openai/gpt-oss-120b`)
   - Evaluates the intake note to identify 2–4 non-definitive possible causes relevant to Indian clinical presentations (e.g., viral fever, sinusitis, pharyngitis) and flags urgent red-flag warning signs using Celsius (°C) and Indian clinical terminology.
3. **Pharmacy Agent** (`openai/gpt-oss-120b`) + **Live OpenFDA Tool**
   - Reviews current medications and calls `search_openfda_drug`.
   - A custom **Indian Brand-to-Generic Resolver** maps common Indian brands (such as *Dolo 650*, *Crocin*, *Combiflam*, *Pan-D*, *Allegra*, *Sinarest*) to their active generic salts (e.g., *Acetaminophen*, *Ibuprofen*, *Pantoprazole*) before querying the live **OpenFDA Drug Labeling API** for real warnings, dosage limits, and interactions.
4. **Consultation Advisor Agent** (`openai/gpt-oss-120b`) + **Live PubMed Tool**
   - Calls `search_pubmed` against the **NCBI PubMed E-utilities API** to retrieve real, peer-reviewed research articles matching the symptoms.
   - Synthesizes all agent outputs into a structured Markdown **Triage Report** with clickable PubMed links, urgency guidance, and Indian emergency helplines (**108** Ambulance / **112** National Emergency).

---

## How I Built It

- **Deterministic Multi-Agent Orchestration (`agents.py`):** Built using AG2 Classic (`ConversableAgent`, `GroupChat`, `GroupChatManager`, `register_function`). Instead of letting an LLM guess the next speaker (which can cause loops and waste tokens), I implemented a custom `speaker_selection_method` state machine that routes tool calls to a dedicated `Tool_Executor` and hands control back to the calling agent automatically.
- **Multi-Model Routing (`config.py`):** Paired Groq's fast `openai/gpt-oss-20b` model for lightweight intake parsing and orchestration with `openai/gpt-oss-120b` for heavy clinical reasoning and tool calling.
- **Real-Time Grounding Without Paid Data APIs (`tools.py`):** Connected the agents to two free, keyless biomedical APIs—**OpenFDA** (bridged via an Indian brand alias map) and **PubMed E-utilities**—so medication warnings and research citations are grounded in live data rather than hallucinated from memory.
- **Full-Stack Web Interface (`server.py` & `static/`):** Wrapped the Python agent pipeline in a **FastAPI** server exposing `POST /api/consult` and serving a custom editorial-style **HTML/CSS/JS** frontend. The UI renders the final Markdown report via `marked.js` alongside an expandable **Agent Collaboration & API Trace** so users can inspect every agent handoff and live API call.

---

## Project Structure

```text
ag2-multi-agent/
├── config.py        # Groq multi-model LLM configuration
├── tools.py         # Indian drug alias resolver + OpenFDA & PubMed API tools
├── agents.py        # AG2 agents, tool registration & custom GroupChat state machine
├── server.py        # FastAPI backend & static file server
├── static/
│   ├── index.html   # Triage form, report viewer & expandable agent trace
│   ├── style.css    # Editorial clinical light theme
│   └── script.js    # Async API client & Markdown rendering
├── requirements.txt
└── .gitignore
```

---

## Local Setup

1. **Create and activate a virtual environment**
   ```bash
   python -m venv venv
   # Windows (PowerShell)
   .\venv\Scripts\activate
   # Linux / WSL / macOS
   source venv/bin/activate
   ```

2. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

3. **Configure environment variables**
   Create a `.env` file in the root directory:
   ```env
   GROQ_API_KEY=your_groq_api_key_here
   ```

4. **Run the application**
   ```bash
   uvicorn server:app --reload
   ```
   Open `http://127.0.0.1:8000` in your browser.

---

## Deployment (Render)

This project is deployed as a Python Web Service on **Render**:

- **Build Command:** `pip install -r requirements.txt`
- **Start Command:** `uvicorn server:app --host 0.0.0.0 --port $PORT`
- **Environment Variable:** `GROQ_API_KEY`

---

## Disclaimer

This application is an educational AI triage prototype and is **not** a substitute for professional medical diagnosis or treatment. For medical emergencies in India, call **108** (Ambulance) or **112** (National Emergency Helpline) immediately.