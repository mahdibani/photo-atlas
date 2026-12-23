# analytics-service

A stateless REST API, written with FastAPI, that answers two questions about the photos:

- **Where were they taken?** Statistics by city, country or continent.
- **Which ones are similar?** Groups of photos whose title and comment have a close meaning.

Full specification: [`docs/analytics-rest.md`](../../docs/analytics-rest.md).

## Endpoints

| Method | Path | Result |
|---|---|---|
| GET, HEAD | `/api/v1/locations/statistics?group_by=country` | Statistics of all photographers |
| GET, HEAD | `/api/v1/photographers/{name}/locations/statistics?group_by=city` | Statistics of one photographer |
| GET, HEAD | `/api/v1/photographers/{name}/semantic-groups` | Groups of similar photos |
| GET | `/health` | Used by the health checks |

`limit` and `offset` select a page. The header `X-Total-Count` gives the total number of groups. The interactive documentation is at `/docs`.

## How it works

1. Reads the photographers and their photos from the two photo APIs, never from their databases.
2. Sends all the places to `location-service` in one gRPC call.
3. Counts, sorts and returns one page. Nothing is stored.

For the similar photos, a small offline model ([`potion-base-8M`](https://huggingface.co/minishlab/potion-base-8M), run with `model2vec`) turns each description into 256 numbers. A photo joins the closest group if the cosine similarity is at least 0.4. Otherwise it starts a new group.

## Files

| File | Role |
|---|---|
| `main.py` | Routes, parameters, error format |
| `clients.py` | HTTP and gRPC clients, with timeouts |
| `aggregator.py` | Statistics |
| `semantic.py` | Groups of similar photos |
| `exceptions.py` | One class per kind of error |

## Limits

- Each request reads every photo again: always exact, but slow with thousands of photos. A cache or a bulk endpoint would be the next step.
- The model is made for English, and the groups depend on the order of the photos.
- A dependency that fails gives 502, 503 or 504, never a partial result.

## Configuration

| Variable | Default | Role |
|---|---|---|
| `PHOTOGRAPHER_HOST`, `PHOTOGRAPHER_PORT` | `photographer`, `8000` | Address of `photographer-service` |
| `PHOTO_HOST`, `PHOTO_PORT` | `photo`, `8000` | Address of `photo-service` |
| `LOCATION_GRPC_HOST`, `LOCATION_GRPC_PORT` | `location`, `50052` | Address of `location-service` |
| `SERVICE_IDENTITY` | `analytics-service` | Identity sent to `photographer-service` |
| `HTTP_TIMEOUT_SECONDS`, `GRPC_TIMEOUT_SECONDS` | `5.0` | Timeouts |
| `EMBEDDING_MODEL_PATH` | `/app/model` | Folder of the model, downloaded when the image is built |
| `SEMANTIC_SIMILARITY_THRESHOLD` | `0.4` | Minimum similarity to join a group |

## Run the tests

From this folder, with Python 3.12:

```bash
pip install -r requirements-test.txt setuptools==81.0.0
python -m grpc_tools.protoc -I./proto --python_out=. --grpc_python_out=. ./proto/location.proto
pytest
```

The test that uses the real model is skipped when the model is not installed. It runs in the Docker image:

```bash
docker build --target analytics-dev -t analytics-test .
docker run --rm analytics-test pytest
```
