# NyayaBot — Indian Educational Law Research Suite

NyayaBot is a citation-focused RAG (Retrieval-Augmented Generation) chatbot built for researchers, law students, and legal practitioners who need fast, authoritative answers drawn directly from Indian educational legislation — with precise Act → Chapter → Section → Text citations for every response.

---

## Features

- **3-Stage RAG Pipeline** — Vector similarity search (ChromaDB) + structured SQL retrieval + LLM synthesis
- **Precise citations** — Every answer is anchored to a specific section of an Act (UGC Act, RTE Act, AICTE Act, etc.)
- **Thread-based conversations** — Persistent research sessions stored per user
- **JWT authentication** — Secure local auth with SQLite user store
- **Minimalist editorial UI** — Clean black-and-white interface built for focused legal research

---

## Repository Structure

```
.
├── backend/                 # FastAPI application
│   ├── app/                 # Routes, models, RAG pipeline
│   ├── scripts/             # Data ingestion & indexing scripts
│   └── requirements.txt
├── frontend/                # React + TypeScript (Vite)
│   ├── src/
│   │   ├── components/      # AuthCard, Sidebar, ChatPane, CitationStack
│   │   ├── context/         # ChatContext (state & API calls)
│   │   ├── hooks/
│   │   └── services/        # api.ts (fetch wrappers)
│   └── index.html
├── data/                    # Raw legal documents (PDFs, processed chunks)
└── education_laws/          # Structured law data
```

---

## Tech Stack

| Layer | Technology |
|---|---|
| Backend | FastAPI (Python) |
| Auth & DB | SQLite + SQLAlchemy + JWT |
| RAG & Vector Search | LlamaIndex + ChromaDB (persistent) |
| Frontend | React 18 + TypeScript + Vite |
| Styling | Vanilla CSS — Minimalist Monochrome design system |

---

## Getting Started

### Prerequisites

- Python 3.10+
- Node.js 18+

### Backend

```bash
cd backend

# Create and activate virtual environment
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # macOS/Linux

# Install dependencies
pip install -r requirements.txt

# Copy and configure environment variables
cp .env.example .env
# Edit .env with your LLM API key and secret

# Run the development server
uvicorn app.main:app --reload --port 8000
```

### Frontend

```bash
cd frontend

# Install dependencies
npm install

# Copy environment config
cp .env.example .env

# Start the dev server
npm run dev
```

The frontend will be available at `http://localhost:5173` and expects the backend at `http://localhost:8000`.

---

## Environment Variables

Copy `backend/.env.example` to `backend/.env` and fill in:

| Variable | Description |
|---|---|
| `SECRET_KEY` | JWT signing secret |
| `OPENAI_API_KEY` | LLM provider API key |
| `CHROMA_DB_PATH` | Path to ChromaDB persistence directory |

---

## Legal Coverage

Currently indexes the following Indian legislation:

- University Grants Commission Act, 1956
- Right to Education Act, 2009
- All India Council for Technical Education Act, 1987
- *(more acts added via ingestion scripts in `backend/scripts/`)*

---

## License

MIT
