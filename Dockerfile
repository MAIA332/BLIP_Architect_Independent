FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
RUN useradd -u 10001 -m adapter
COPY pyproject.toml ./
COPY blip_architect ./blip_architect
RUN pip install --no-cache-dir '.[server]'
USER adapter
EXPOSE 8799
CMD ["uvicorn", "blip_architect.server:app", "--host", "0.0.0.0", "--port", "8799", "--workers", "2"]
