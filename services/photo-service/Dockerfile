FROM python:3.12.8-slim AS base
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Generates the Python client of tags-service
FROM base AS proto-gen
RUN pip install --no-cache-dir grpcio-tools==1.71.0
COPY proto/ ./proto/
RUN python -m grpc_tools.protoc -I./proto --python_out=. --grpc_python_out=. proto/tags.proto

FROM proto-gen AS test
COPY requirements-test.txt .
RUN pip install --no-cache-dir -r requirements-test.txt
COPY *.py ./
CMD ["pytest", "-q"]

FROM base AS production
COPY --from=proto-gen /app/tags_pb2.py /app/tags_pb2_grpc.py ./
COPY config.py models.py store.py clients.py main.py ./
RUN useradd --create-home --uid 1000 appuser
USER 1000
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=5s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8000/health', timeout=3)"]
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
