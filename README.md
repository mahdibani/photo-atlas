# Photo Atlas

[![CI](https://github.com/mahdibani/photo-atlas/actions/workflows/ci.yml/badge.svg)](https://github.com/mahdibani/photo-atlas/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![Go](https://img.shields.io/badge/Go-1.24-00ADD8?logo=go&logoColor=white)
![Kubernetes](https://img.shields.io/badge/Kubernetes-k3s-326CE5?logo=kubernetes&logoColor=white)
![OpenTofu](https://img.shields.io/badge/OpenTofu-Azure-7B42BC?logo=opentofu&logoColor=white)

A photo-sharing application made of microservices. It shows where photos were taken, and groups the ones that tell a similar story.

**Deployed on Microsoft Azure**, on a Kubernetes cluster (k3s) with HTTPS.

### 🌍 [Open the live demo](https://photo-atlas-1e364e.austriaeast.cloudapp.azure.com)

The server is turned off when it is not used, to control its cost. If the page does not open, the screenshots below show the application, and you can [run it locally](#run-it-locally) with one command.

*Academic project carried out at [IMT Atlantique](https://www.imt-atlantique.fr/en).*

![A gallery with eight photos, their places and their tags](docs/images/gallery.jpg)

| Photos by country | Similar photos, in dark mode |
|---|---|
| ![Bar chart of the photos by country](docs/images/places.jpg) | ![Two photos of bridges at night in the same group](docs/images/similar.jpg) |

## Highlights

- **Six services** in Python, Go and JavaScript, which communicate with REST and gRPC.
- **Groups photos by meaning, without an external AI service.** A small embedding model compares the descriptions: "Bridge at night" and "River at night" are in the same group.
- **Security in depth.** Login with Keycloak, tokens checked by the gateway, permissions checked by the services, and network rules between them.
- **Everything is code.** OpenTofu creates the server, Ansible configures it, and Kubernetes runs the application.
- **Tested like a user.** The CI starts the whole application, and two users share photos in a real browser.

## Architecture

```mermaid
flowchart LR
    user([Browser]) -->|HTTPS| caddy[Caddy]
    caddy --> gateway[API gateway<br>APISIX]
    gateway --> frontend[frontend]
    gateway --> keycloak[Keycloak] --> postgres[(PostgreSQL)]
    gateway --> photographer[photographer-service]
    gateway --> photo[photo-service]
    gateway --> analytics[analytics-service]
    photo -->|gRPC| tags[tags-service]
    photo --> photographer
    analytics --> photographer
    analytics --> photo
    analytics -->|gRPC| location[location-service]
    photographer --> mongo[(MongoDB)]
    photo --> mongo
```

| Service | Built with | Role |
|---|---|---|
| [`frontend`](services/frontend/README.md) | JavaScript, nginx | Web page: galleries, places and similar photos |
| [`photographer-service`](services/photographer-service/README.md) | Python, FastAPI, MongoDB | Photographer profiles |
| [`photo-service`](services/photo-service/README.md) | Python, FastAPI, MongoDB | Photos and their descriptions |
| [`tags-service`](services/tags-service/README.md) | Go, gRPC | Describes an image: shape, brightness, main colour |
| [`location-service`](services/location-service/README.md) | Python, gRPC | Turns a text such as "Paris, France" into a city, a country and a continent, with an offline dataset |
| [`analytics-service`](services/analytics-service/README.md) | Python, FastAPI, model2vec | Statistics by place, and groups of similar photos |

The contracts are documented: [gRPC for the locations](docs/location-grpc.md) and [REST for the statistics](docs/analytics-rest.md).

## Technical choices

| Choice | Why |
|---|---|
| gRPC between internal services, REST for the browser | Typed contracts and fast calls inside, a simple API outside |
| The gateway checks the identity, the services check the permissions | The gateway knows who the user is, but only the services know who owns a photo |
| A small static embedding model instead of a large one | No GPU, no paid API, and about 110 MB of memory for the whole service |
| An upload works without `tags-service` | A secondary service must not block the main feature |
| k3s on one server instead of a managed cluster | A real Kubernetes that fits in 4 GB of memory and a small budget |
| APISIX without a database | The routes are a file in Git, reviewed like the code |

## Security

- **Login.** Keycloak manages the accounts and the passwords. The page uses the authorization code flow with PKCE and keeps the token in memory only.
- **Gateway.** It checks the signature, the expiry and the audience of each token. It removes identity headers sent by clients.
- **Permissions.** Only the owner of a gallery can change it. A test tries to break this rule on each push.
- **Network.** On Kubernetes, each service receives calls only from the services that need it, and each one has its own database user.
- **Containers.** They do not run as root and have no special rights.
- **Server.** Only ports 80 and 443 are public. SSH accepts one address and no password. The administration console of Keycloak is not public.
- **Secrets.** There is no password in this repository: they are created on the server.

## Run it locally

You need Docker with about 4 GB of free memory.

```bash
docker compose up -d --build --wait
```

Open http://localhost:8088 and create an account. No real email address is needed: nothing is sent.

```bash
docker compose down   # add -v to delete the accounts and the photos too
```

<details>
<summary>API documentation and other ports</summary>

The documentation of the APIs is on http://localhost:8001/docs (photographers), http://localhost:8002/docs (photos) and http://localhost:8003/docs (statistics). These ports skip the gateway and are open on your computer only.

If a port is already used, choose another one with the variables `GATEWAY_PORT`, `PHOTOGRAPHER_PORT`, `PHOTO_PORT` or `ANALYTICS_PORT`.

</details>

## Tests

| Level | Command | What it checks |
|---|---|---|
| Services | `sh scripts/unit-tests.sh` | Each service alone, with a real MongoDB |
| Integration | `sh scripts/smoke-test.sh` | The services together, without the gateway |
| End to end | `pytest tests/e2e` | Two users in a real browser: login, photos, permissions |

The last two need the application to be running. For the browser:

```bash
pip install -r tests/e2e/requirements.txt
playwright install chromium
```

## CI and deployment

```mermaid
flowchart LR
    push([Push]) --> unit[Test each service]
    push --> infra[Check the infrastructure files]
    unit --> app[Start and test<br>the whole application]
    infra --> app
    app -->|main| images[Publish the<br>tested images]
    images --> deploy[Deploy with Ansible]
    deploy --> k3s[Kubernetes on Azure]
```

[GitHub Actions](.github/workflows/ci.yml) publishes exactly the images that passed the tests. Their version is the identifier of the commit, so it is always possible to know which code is running, and to go back.

The deployment is one command. The server also stops by itself to save its cost: see [Infrastructure](infra/README.md).

## Repository

```
services/    the six services, each with its tests and its documentation
gateway/     routes and token checks (APISIX)
keycloak/    configuration of the login
k8s/         the application on Kubernetes
infra/       the server: OpenTofu and Ansible
tests/e2e/   tests in a real browser
scripts/     tests of the services
docs/        API contracts and screenshots
```
