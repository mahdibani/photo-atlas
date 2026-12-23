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
