# photo-service

REST API of the photos, written with FastAPI and MongoDB.

| Method | Path | Who | Result |
|---|---|---|---|
| GET | `/gallery/{name}?offset=0&limit=10` | Anyone who can reach the service | One page of photos, with `X-Total-Count` |
| POST | `/gallery/{name}` | **Owner only** | Uploads a JPEG or PNG file, 10 MB at most: 201 and `Location` |
| GET | `/photo/{name}/{id}` | Anyone who can reach the service | The image |
| GET | `/photo/{name}/{id}/attributes` | Anyone who can reach the service | Title, comment, location, tags, date |
| PUT | `/photo/{name}/{id}/attributes` | **Owner only** | Replaces title, comment and location |
| DELETE | `/photo/{name}/{id}` | **Owner only** | Deletes the photo |

## Design

- **Authorization.** The gateway knows who the user is, but not who owns a gallery. The service asks `photographer-service` which profile belongs to the user, and answers 403 if it is not the owner of the gallery.
- **Tags are optional.** They come from `tags-service` over gRPC. If it is down, the photo is stored without tags.
- **Files are checked.** The type comes from the content of the file, not from its name.
- **Numbers are never reused.** The counter is updated atomically, so two uploads at the same time get two numbers.

## Configuration

| Variable | Default |
|---|---|
| `MONGO_URL` | `mongodb://mongo:27017` |
| `DATABASE_NAME` | `photos` |
| `PHOTOGRAPHER_URL` | `http://photographer:8000` |
| `TAGS_TARGET` | `tags:50051` |
| `TIMEOUT_SECONDS` | `5` |

## Run the tests

They use a real MongoDB and a real gRPC server. Only `photographer-service` is simulated.

```bash
docker run -d --rm --name test-mongo -p 127.0.0.1:27017:27017 mongo:7.0
pip install -r requirements-test.txt
python -m grpc_tools.protoc -I./proto --python_out=. --grpc_python_out=. proto/tags.proto
pytest
docker stop test-mongo
```
