# location-service

A stateless gRPC service that turns a text such as "Paris, France" into a city, a country and a continent. It works offline.

Full contract: [`docs/location-grpc.md`](../../docs/location-grpc.md).

## Files

| File | Role |
|---|---|
| `proto/location.proto` | The contract. The Python client and server code is generated from it and is not committed |
| `classifier.py` | Finds the place. Knows nothing about gRPC |
| `server.py` | gRPC server: checks the limits, calls the classifier, returns gRPC errors |
| `healthcheck.py` | Small client used by the container health checks |
| `data/country_aliases.json` | Other country names: abbreviations and French names |

## Behaviour

| Input | Result |
|---|---|
| `Paris, France` | Paris, France, Europe |
| `TinyVillage, France` | France, Europe. The city is unknown, the country is certain |
| `Springfield` | `AMBIGUOUS`: several cities have this name, and the service does not guess |
| `Narnia` | `UNRESOLVED` |

The data comes from [GeoNames](https://www.geonames.org/) through the `geonamescache` package: all countries, and cities with more than 15,000 inhabitants.

## Configuration

| Variable | Default | Role |
|---|---|---|
| `GRPC_PORT` | `50052` | Listening port |
| `COUNTRY_ALIASES_PATH` | `data/country_aliases.json` | File of other country names |
| `MAX_CONCURRENT_REQUESTS` | `64` | Above this limit, the service answers `RESOURCE_EXHAUSTED` |

## Run the tests

With Docker, from this folder:

```bash
docker build --target location-dev -t location-test .
docker run --rm location-test pytest
```

Or with Python 3.12:

```bash
pip install -r requirements-test.txt setuptools==81.0.0
python -m grpc_tools.protoc -I./proto --python_out=. --grpc_python_out=. ./proto/location.proto
pytest
```

## Run the service

```bash
docker build --target production -t location-service .
docker run --rm -p 50052:50052 location-service
```
