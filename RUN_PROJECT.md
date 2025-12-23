# How to Run the Projects

## RAG System Backend (Flask)

```bash
cd "/Users/wael/Documents/work/genral Rag/Genral Rag System/CoreKnowledgeBase"
source venv/bin/activate
./venv/bin/python3 scripts/app_modular.py
```
**Or as a single command:**
```bash
cd "/Users/wael/Documents/work/genral Rag/Genral Rag System/CoreKnowledgeBase" && ./venv/bin/python3 scripts/app_modular.py
```
The RAG backend will start on `http://localhost:5000`.

**Note:** Use `./venv/bin/python3` directly to ensure the venv's Python is used (the venv's `python3` symlink may point to system Python).

---
## CRM System Backend (Flask)

**Note:** If the venv was created on Windows or has issues, recreate it for macOS:

```bash
cd "/Users/wael/Documents/work/genral Rag/PythonReact/backend"
rm -rf venv
python3 -m venv venv
source venv/bin/activate
python3 -m pip install --upgrade pip
pip install -r requirements.txt
```

**Note:** The `requirements.txt` has been updated:
- `alembic==1.16.5` (latest available version)
- Added `pytz==2024.1` (required for timezone handling)

**Then run:**
```bash
cd "/Users/wael/Documents/work/genral Rag/PythonReact/backend"
source venv/bin/activate
python main.py
```

**Or as a single command (after venv is set up):**
```bash
cd "/Users/wael/Documents/work/genral Rag/PythonReact/backend" && source venv/bin/activate && python main.py
```

**Alternative (if venv is properly set up):**
```bash
cd "/Users/wael/Documents/work/genral Rag/PythonReact/backend" && ./venv/bin/python main.py
```

The CRM backend will start on `http://localhost:8080`.

---
## Frontend (Next.js)

```bash
cd "/Users/wael/Documents/work/genral Rag/Genral Rag System/Enhanced-Frontend/YoumnaCore"
```
```bash
npm install
```
```bash
npm run dev
```
**Or as a single command:**
```bash
cd "/Users/wael/Documents/work/genral Rag/Genral Rag System/Enhanced-Frontend/YoumnaCore" && npm run dev
```
The frontend will start on `http://localhost:3000`.

---
## CRM System Frontend (React/Vite)

```bash
cd "/Users/wael/Documents/work/genral Rag/PythonReact/frontend"
npm install
npm run dev
```

**Or as a single command:**
```bash
cd "/Users/wael/Documents/work/genral Rag/PythonReact/frontend" && npm install && npm run dev
```

The CRM frontend will start on `http://localhost:5173` (or another port if 5173 is busy, Vite will display the actual port).

---

## Running All Services

To run all services simultaneously, open separate terminal windows/tabs:

1. **Terminal 1 - RAG Backend** (Port 5000)
2. **Terminal 2 - CRM Backend** (Port 8080)  
3. **Terminal 3 - RAG Frontend** (Port 3000)
4. **Terminal 4 - CRM Frontend** (Port 5173)

---



cd "/Users/wael/Documents/work/genral Rag/Genral Rag System/CoreKnowledgeBase" && ./venv/bin/python3 scripts/app_modular.py

cd "/Users/wael/Documents/work/genral Rag/PythonReact/backend" && source venv/bin/activate && python main.py

cd "/Users/wael/Documents/work/genral Rag/Genral Rag System/Enhanced-Frontend/YoumnaCore" && npm run dev

cd "/Users/wael/Documents/work/genral Rag/PythonReact/frontend" && npm install && npm run dev
