# Multi-stage Dockerfile for analytics-service (REST)

FROM python:3.12.8-slim AS base

WORKDIR /app

RUN apt-get update && \
    apt-get install -y --no-install-recommends curl && \
    rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt setuptools==81.0.0

# Download the embedding model at build time: the pod never needs Internet.
RUN python -c "from model2vec import StaticModel; StaticModel.from_pretrained('minishlab/potion-base-8M').save_pretrained('/app/model')"

# ##################################
# Proto generation stage
# ##################################

FROM base AS proto-gen

COPY proto/location.proto ./proto/
RUN python -m grpc_tools.protoc \
    -I./proto \
    --python_out=. \
    --grpc_python_out=. \
    ./proto/location.proto

# ##################################
# Development / Test stage
# ##################################

FROM proto-gen AS analytics-dev

COPY requirements-test.txt .
RUN pip install --no-cache-dir -r requirements-test.txt

COPY start-uvicorn.sh /app/
RUN chmod +x /app/start-uvicorn.sh

COPY config.py exceptions.py clients.py aggregator.py semantic.py main.py conftest.py pytest.ini test_location_analytics.py test_semantic_groups.py test_photographer_identity.py test_contract.py ./

EXPOSE 8000

HEALTHCHECK --interval=10s --timeout=5s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

CMD ["/app/start-uvicorn.sh"]

# ##################################
# Production stage
# ##################################

FROM base AS production

COPY --from=proto-gen /app/location_pb2.py /app/location_pb2_grpc.py ./
COPY config.py exceptions.py clients.py aggregator.py semantic.py main.py start-uvicorn.sh ./
RUN chmod +x /app/start-uvicorn.sh

RUN useradd -m -u 1000 appuser && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

HEALTHCHECK --interval=10s --timeout=5s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

CMD ["/app/start-uvicorn.sh"]
