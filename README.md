# AI Popup Builder

An AI-powered marketing popup generator for small businesses.

## MVP architecture
- `backend/`: FastAPI service for safe website analysis and OpenAI-powered popup generation.
- `frontend/`: Next.js app for URL input, generation, and popup preview.

## Requirements
- Python 3.11+
- Node.js 20+
- OpenAI API key

## Run locally

### Backend
```bash
cd backend
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env  # add OPENAI_API_KEY
uvicorn app.main:app --reload --port 8000
```

### Frontend
```bash
cd frontend
npm install
cp .env.local.example .env.local
npm run dev
```

Open http://localhost:3000. The API runs at http://localhost:8000.

## Current scope
Milestone 1 includes website context extraction and three structured popup concepts. The website fetcher only permits public HTTP/HTTPS destinations and rejects localhost/private network addresses. It is an MVP safeguard, not a substitute for production-grade egress controls and DNS-rebinding protection.
