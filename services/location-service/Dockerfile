# Multi-stage Dockerfile for location-service (gRPC)

FROM python:3.12.8-slim AS base

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt setuptools==81.0.0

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

FROM proto-gen AS location-dev

COPY requirements-test.txt .
RUN pip install --no-cache-dir -r requirements-test.txt

COPY config.py classifier.py server.py healthcheck.py conftest.py pytest.ini test_location_service.py ./
COPY data/ ./data/

EXPOSE 50052

HEALTHCHECK --interval=10s --timeout=5s --start-period=5s --retries=3 \
    CMD python healthcheck.py

CMD ["python", "server.py"]

# ##################################
# Production stage
# ##################################

FROM base AS production

COPY --from=proto-gen /app/location_pb2.py /app/location_pb2_grpc.py ./
COPY config.py classifier.py server.py healthcheck.py ./
COPY data/ ./data/

RUN useradd -m -u 1000 appuser && chown -R appuser:appuser /app
USER appuser

EXPOSE 50052

HEALTHCHECK --interval=10s --timeout=5s --start-period=5s --retries=3 \
    CMD python healthcheck.py

CMD ["python", "server.py"]
