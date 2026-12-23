# photographer-service

REST API of the photographer profiles, written with FastAPI and MongoDB.

| Method | Path | Who | Result |
|---|---|---|---|
| GET | `/photographers?offset=0&limit=10` | Logged-in user | One page of names, with `X-Total-Count` |
| POST | `/photographers` | Logged-in user | Creates the user's profile: 201 and `Location` |
| GET | `/photographers/me` | Logged-in user | The user's own profile |
| GET | `/photographers/{name}` | Anyone who can reach the service | A profile |
| PUT, DELETE | `/photographers/{name}` | **Owner only** | Replaces or deletes the profile, or 403 |

## Design

- **Identity.** The gateway checks the token and adds the user's claims in the header `X-Userinfo`. The service trusts this header, so it must never be reachable without the gateway.
- **Owner.** A profile is linked to the claim `sub`, which never changes, and not to a user name. It is never returned by the API.
- **Deleted names stay reserved.** The personal data is erased, but nobody else can take the name and become the owner of the photos left in the gallery.

## Configuration

| Variable | Default |
|---|---|
| `MONGO_URL` | `mongodb://mongo:27017` |
| `DATABASE_NAME` | `photographers` |

## Run the tests

They use a real MongoDB:

```bash
docker run -d --rm --name test-mongo -p 127.0.0.1:27017:27017 mongo:7.0
pip install -r requirements-test.txt
pytest
docker stop test-mongo
```
