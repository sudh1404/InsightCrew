# InsightCrew, one image: the React app, the FastAPI crew API and the SQLite database.
#
#   docker build -t insightcrew .
#   docker run -p 8000:8000 insightcrew
#
# Stage 1 builds the React app with Node, stage 2 installs the Python dependencies with uv,
# builds the SQLite database from the committed CSVs at image build time (about 10 seconds) and
# records the demo answers from it, so the running container needs no model keys and no network.

# ---- Stage 1: the React app ------------------------------------------------------------------
FROM node:22-slim AS web
WORKDIR /app/web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

# ---- Stage 2: the API, serving the built app and the data ------------------------------------
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

RUN pip install --no-cache-dir uv

WORKDIR /app

# Dependencies first, so a code change does not re-resolve them.
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev --no-install-project

COPY . .
COPY --from=web /app/web/dist ./web/dist

# Build data/olist.db from data/raw, then record demo/answers.json from that database.
RUN .venv/bin/python data/build_database.py \
 && .venv/bin/python scripts/build_demo_answers.py

ENV DEMO_MODE=1 \
    PATH="/app/.venv/bin:$PATH"

EXPOSE 8000
CMD ["sh", "-c", "uvicorn api.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
