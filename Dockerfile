FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    OLLAMA_HOST=http://host.docker.internal:11434 \
    DATABASE_PATH=/app/data/oasios.db \
    STREAMLIT_SERVER_ADDRESS=0.0.0.0 \
    STREAMLIT_SERVER_PORT=8501

WORKDIR /app

COPY pyproject.toml README.md main.py run_experiment.py ./
COPY core/ ./core/
COPY database/ ./database/
COPY parameter_engine/ ./parameter_engine/
COPY scenario_engine/ ./scenario_engine/
COPY validation/ ./validation/
COPY signal_intelligence/ ./signal_intelligence/
COPY genetic_algorithm/ ./genetic_algorithm/
COPY composition/ ./composition/
COPY forecasting/ ./forecasting/
COPY simulation/ ./simulation/
COPY analysis/ ./analysis/
COPY interface/ ./interface/
COPY api/ ./api/
COPY tools/ ./tools/
COPY config/ ./config/
COPY prompts/ ./prompts/
COPY docs/ ./docs/

RUN pip install --no-cache-dir -e ".[api]" && mkdir -p /app/data /app/logs

VOLUME ["/app/data"]
EXPOSE 8501 8000

CMD ["python", "main.py", "dashboard", "--port", "8501"]
