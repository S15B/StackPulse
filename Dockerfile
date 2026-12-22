FROM node:24-alpine AS ui
WORKDIR /ui
COPY frontend/package*.json ./
RUN npm ci --ignore-scripts
COPY frontend/ui.jsx frontend/lab.jsx ./
RUN ./node_modules/.bin/esbuild ui.jsx --bundle --minify --outfile=app.js

FROM python:3.13-slim
WORKDIR /app
RUN pip install --no-cache-dir uv==0.12.23
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev
ENV PATH="/app/.venv/bin:$PATH"
COPY monitor.py links.py lexicon.py analytics.py core.py db.py service.py worker.py frontend/index.html ./
COPY skill_model.py ./
COPY data/demo.json.gz data/model.json data/skill_weights.json ./data/
COPY --from=ui /ui/app.js ./
RUN version=$(sha256sum app.js | cut -c1-16) && sed -i "s|/app.js|/app.js?v=$version|" index.html
RUN mkdir /pool && chown 65534 /pool
USER 65534
