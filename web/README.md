# InsightCrew web app

React + TypeScript + Vite + Tailwind CSS + Recharts. Talks to the FastAPI server in [`../api/main.py`](../api/main.py).

```bash
npm install
npm run dev      # http://localhost:5173, proxies /api to http://localhost:8000
npm run build    # writes dist/, which the API server then serves at http://localhost:8000
```

Start the API first, from the project root: `uv run uvicorn api.main:app --port 8000`.

| Folder | Contents |
|---|---|
| `src/App.tsx` | Page layout, conversation state |
| `src/components/` | Sidebar, KPI cards, chat messages, charts, "How this was calculated" panel, composer |
| `src/lib/` | API client, types matching the crew's artifacts, number/date formatting |
