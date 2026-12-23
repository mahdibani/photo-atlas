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
| `location-service` | gRPC | Turns a text such as "Paris, France" into a city, a country and a continent, with an offline dataset |
| `analytics-service` | REST | Statistics by place, and groups of photos with similar descriptions |
| `photographer-service` | REST | Photographer profiles |
| `photo-service` | REST | Photos and their attributes |
| `tags-service` | gRPC | Tags of a photo |

## Run locally

With Docker:

```bash
docker compose up -d --build --wait
sh scripts/smoke-test.sh   # checks that the services work together
docker compose down        # add -v to delete the photos too
```

| Service | Documentation |
|---|---|
| `photographer-service` | http://localhost:8001/docs |
| `photo-service` | http://localhost:8002/docs |
| `analytics-service` | http://localhost:8003/docs |

Another port: `ANALYTICS_PORT=8013 docker compose up -d`. There is no gateway or login in this mode, so the ports are open on your computer only.
