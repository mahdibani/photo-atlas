# Photo Atlas

A photo-sharing application made of microservices. It shows where photos were taken and groups the ones that describe similar things.


## Architecture

```mermaid
flowchart LR
    user([Browser]) -->|HTTPS| gateway[API gateway]
    gateway --> keycloak[Keycloak]
    gateway --> frontend[Web page]
    gateway --> photographer[photographer-service]
    gateway --> photo[photo-service]
    gateway --> analytics[analytics-service]
    photo -->|gRPC| tags[tags-service]
    photo --> photographer
    analytics -->|HTTP| photographer
    analytics -->|HTTP| photo
    analytics -->|gRPC| location[location-service]
    photographer --> mongo[(MongoDB)]
    photo --> mongo
```

| Service | API | Role |
|---|---|---|
| `frontend` | Web page | Login, galleries, places and similar photos |
| `location-service` | gRPC | Turns a text such as "Paris, France" into a city, a country and a continent, with an offline dataset |
| `analytics-service` | REST | Statistics by place, and groups of photos with similar descriptions |
| `photographer-service` | REST | Photographer profiles |
| `photo-service` | REST | Photos and their attributes |
| `tags-service` | gRPC | Tags of a photo |

## Security

- **Keycloak** manages the accounts and the passwords. The page uses the authorization code flow with PKCE.
- **The gateway (APISIX)** checks the token of each API call: signature, expiry and audience. It then tells the services who the user is, and removes this header when a client tries to send it.
- **The services** check what the user may do: only the owner of a gallery can change it.
- The administration console of Keycloak is not reachable through the gateway.

## Run locally

With Docker:

```bash
docker compose up -d --build --wait
```

Open http://localhost:8088 and create an account. No real email address is needed: nothing is sent.

```bash
docker compose down   # add -v to delete the accounts and the photos too
```

If a port is already used, choose another one with the variables `GATEWAY_PORT`, `PHOTOGRAPHER_PORT`, `PHOTO_PORT` or `ANALYTICS_PORT`.

The documentation of the APIs is on http://localhost:8001/docs (photographers), http://localhost:8002/docs (photos) and http://localhost:8003/docs (statistics). These ports skip the gateway and are open on your computer only.

## Tests

Each service has its own tests, described in its folder. Two more tests use the whole application:

```bash
sh scripts/smoke-test.sh          # the services together, without the gateway

pip install -r tests/e2e/requirements.txt
playwright install chromium
pytest tests/e2e                  # two users in a real browser
```
