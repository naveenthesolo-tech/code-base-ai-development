# Codebase Chat AI - Single-Page Developer Assistant

Codebase Chat AI is an AI-powered codebase search and conversation assistant. Users paste any public GitHub repository URL. The backend clones the repository, parses it using tree-sitter, indexes it in a Qdrant vector database, and serves a fully responsive vanilla single-page HTML5/CSS3/JavaScript developer dashboard.

---

## Technical Stack

- **Frontend**: Vanilla HTML5, CSS3, JavaScript (using CDNs for marked.js, Prism.js, lucide icons). Zero compile step required.
- **Backend**: Python, FastAPI, GitPython, tree-sitter, OpenAI API, Qdrant database, python-dotenv.

---

## Directory Structure

```
codebase-chat/
├── backend/
│   ├── app/
│   │   ├── api/          # FastAPI routers
│   │   ├── rag/          # parser, vector DB loaders
│   │   ├── services/     # chat reasoning, repo cloner
│   │   ├── utils/        # logging, settings configs
│   │   ├── static/       # static folder
│   │   ├── templates/    # HTML templates
│   │   └── main.py       # main entry point
│   ├── requirements.txt
│   ├── .env.example
│   └── .env
└── frontend/
    ├── index.html        # dashboard layout
    ├── style.css         # semantic custom layout css
    └── script.js         # browser app controller
```

---

## Installation & Launch

### Prerequisites

- **Python 3.12+**
- **Git CLI** (installed and in your system PATH)

### 1. Setup Environment

1. Navigate to the backend folder:
   ```bash
   cd backend
   ```

2. Create a virtual environment and activate it:
   ```bash
   # Windows (PowerShell)
   python -m venv venv
   .\venv\Scripts\activate

   # macOS/Linux
   python3 -m venv venv
   source venv/bin/activate
   ```

3. Install the dependencies:
   ```bash
   pip install -r requirements.txt
   ```

4. Create your `.env` configuration file:
   ```bash
   copy .env.example .env
   ```

5. Open `.env` and fill in your **OpenAI API Key**:
   ```env
   OPENAI_API_KEY=sk-proj-xxxxxx...
   ```

---

### 2. Start the Server

Start the FastAPI application:
```bash
uvicorn app.main:app --port 8000
```

Open your web browser and navigate to **[http://127.0.0.1:8000](http://127.0.0.1:8000)**. The FastAPI server hosts the backend endpoints under `/api` and serves the frontend dashboard files directly at `/`!
