# MiniDB Studio 3.0v
React + FastAPI interface for the custom MiniDB v2 disk-resident B+ tree engine. Local single-process educational database.

## Run (two terminals)
Python 3.10+ and Node.js 20.19+ or 22.12+ recommended.

Terminal 1 (project root):
```
python -m pip install -r requirements.txt
python -m uvicorn api:app --host 127.0.0.1 --port 8000
```
Terminal 2 (project root):
```
cd frontend
npm install
npm run dev
```
Open http://127.0.0.1:5173. Execute one SQL statement at a time. Create a table using Quick Start, then insert and select. Web database defaults to web.db; do not open the same file simultaneously with CLI or Tkinter. Stop with Ctrl+C.

## Features
Monaco SQL editor, schema explorer, query results, CSV export, session history, actual B+ tree pages (up to 500), LRU cache inspection and engine counters. EXPLAIN uses the existing rule-based engine. React Flow and Recharts provide visualizations. No SQLite dependency except benchmark reference.

## Tests
`python -m unittest -v` and `python benchmark.py` from root. Frontend build: `npm run build` inside frontend.

## Limitations
No authentication, remote deployment, WAL, transactions, secondary indexes, full deletion rebalancing or concurrent database processes. History is session-only. No custom schema autocomplete, multiple editor tabs, live split animation or benchmark chart. CSS is custom rather than Tailwind. API serializes access within one process; use one uvicorn worker only. Do not expose to public internet. Existing v2 file format retained.
