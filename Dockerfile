# Join the model parts (GitHub does not accept files over 100 MB) and check the result
FROM python:3.12-slim AS model
WORKDIR /m
COPY ocrtx/modelfile.py ./
COPY models ./models
RUN python modelfile.py join models && rm -f models/model.onnx.*

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN useradd --no-create-home app
# --chown: the source files may be readable by their owner only
COPY --chown=app:app --from=model /m/models ./models
COPY --chown=app:app api.py ./
COPY --chown=app:app ocrtx ./ocrtx
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')"
CMD ["uvicorn", "api:app", "--host", "0.0.0.0", "--port", "8000"]
