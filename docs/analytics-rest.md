# Photo Location Analytics — REST Specification

## 1. Purpose and integration

The Photo Location Analytics service provides geographic statistics about photos in the photo gallery application.

It supports aggregations by city, country, and continent, both globally and for an individual photographer.

The service calls:
- The existing Photo service to retrieve photo records and their locations and photographer associations.
- The existing Photographer service when photographer existence or metadata must be verified.
- The Location Classification gRPC service to classify raw location strings into structured geographic information.

The service does not own or modify photo records. It is stateless and computes statistics on demand without a persistent database.

The service must not change the public APIs of the existing Photo, Photographer, or Tags services.

## 2. API conventions

- Base path: `/api/v1`
- Protocol: HTTP
- Representation: JSON
- Character encoding: UTF-8
- Successful GET responses use `Content-Type: application/json`.
- All endpoints are read-only and do not modify persistent state.
- Unknown or ambiguous locations are not silently assigned to a geographic group.
- Collection-like results are paginated using `limit` and `offset`.

## 3. Resources and endpoints

### 3.1 Global location statistics

**URI**

`/api/v1/locations/statistics`

**Methods:** GET, HEAD

Returns statistics across all photographers.

**Query parameters**

- `group_by` (required): `city`, `country`, or `continent`.
- `limit` (optional): maximum number of groups returned; default `20`, minimum `1`, maximum `100`.
- `offset` (optional): number of groups to skip; default `0`, minimum `0`.

Invalid or missing parameters produce `400 Bad Request`.

**Example request**

`GET /api/v1/locations/statistics?group_by=country&limit=10&offset=0`

**Response: 200 OK**

```json
{
  "group_by": "country",
  "total_photos": 250,
  "classified_photos": 238,
  "unclassified_photos": 12,
  "total_groups": 17,
  "limit": 10,
  "offset": 0,
  "groups": [
    {
      "name": "France",
      "photo_count": 75,
      "unique_photographers": 12
    },
    {
      "name": "Tunisia",
      "photo_count": 42,
      "unique_photographers": 8
    }
  ]
}
```

The example values are illustrative.

Field definitions:
- `group_by`: geographic level used for aggregation.
- `total_photos`: number of photos considered, including those with unclassified locations.
- `classified_photos`: number of photos assigned to a valid geographic group at the requested level.
- `unclassified_photos`: number of photos that cannot be assigned to a group at the requested level.
- `total_groups`: total number of distinct groups before pagination.
- `limit` and `offset`: effective pagination values.
- `groups`: the requested page of geographic groups.
- `name`: country or continent name; for city grouping, the city name.
- `photo_count`: number of photos assigned to the group.
- `unique_photographers`: number of distinct photographers represented in the group.

For `group_by=city`, each group includes a `country` field so that cities with the same name in different countries are kept separate.

Groups are ordered by `photo_count` descending, with geographic names in ascending lexicographical order as the tie-breaker.

**HEAD behavior**

`HEAD` accepts the same query parameters as `GET`, applies the same validation and status codes, and returns the same headers without a response body.

### 3.2 Location statistics for a photographer

**URI**

`/api/v1/photographers/{photographer_id}/locations/statistics`

**Methods:** GET, HEAD

Returns geographic statistics for photos belonging to the specified photographer.

**Path parameter**

- `photographer_id`: the stable identifier used by the existing Photographer service.

**Query parameters**

- `group_by` (required): `city`, `country`, or `continent`.
- `limit` (optional): default `20`, minimum `1`, maximum `100`.
- `offset` (optional): default `0`, minimum `0`.

**Example request**

`GET /api/v1/photographers/42/locations/statistics?group_by=country`

**Response: 200 OK**

```json
{
  "photographer_id": "42",
  "group_by": "country",
  "total_photos": 40,
  "classified_photos": 40,
  "unclassified_photos": 0,
  "total_groups": 2,
  "limit": 20,
  "offset": 0,
  "groups": [
    {
      "name": "Tunisia",
      "photo_count": 25,
      "percentage": 62.5
    },
    {
      "name": "France",
      "photo_count": 15,
      "percentage": 37.5
    }
  ]
}
```

The example values are illustrative.

Additional field:
- `photographer_id`: the requested photographer's identifier.
- `percentage`: percentage of the photographer's classified photos assigned to the group, calculated as `photo_count / classified_photos * 100`.

Percentages are rounded to two decimal places. If `classified_photos` is zero, the service returns an empty group list and does not divide by zero.

City groups include both `name` and `country`.

If the photographer does not exist, the service returns `404 Not Found`, provided existence has been verified through the existing Photographer service.

**HEAD behavior**

`HEAD` accepts the same parameters and follows the same validation, dependency handling, and status-code behavior as `GET`, but returns no body.

## 4. Pagination and response headers

Both GET endpoints use offset-based pagination.

Successful responses include:
- `Content-Type: application/json`
- `X-Total-Count`: total number of groups before pagination.

The response body also includes `limit`, `offset`, and `total_groups`.

If `offset` is greater than or equal to the number of groups, the service returns `200 OK` with an empty `groups` array and the correct total count.

The `X-Total-Count` header reports the number of groups, not the number of photos.

No `Location` header is required because the service does not create resources.

## 5. Error format and status codes

All error responses use this format:

```json
{
  "error": {
    "code": "INVALID_PARAMETER",
    "message": "group_by must be city, country, or continent"
  }
}
```

The `code` is a stable machine-readable identifier. The `message` explains the error.

Supported status codes:

- `400 Bad Request`: missing or invalid query parameters, malformed request syntax, invalid pagination values, or invalid path identifiers.
- `404 Not Found`: the requested photographer does not exist.
- `405 Method Not Allowed`: unsupported HTTP method. Include the `Allow` header listing supported methods.
- `502 Bad Gateway`: an upstream service returns an invalid response or an unexpected upstream error.
- `503 Service Unavailable`: a required upstream service is unavailable.
- `504 Gateway Timeout`: a required upstream service exceeds its configured timeout.

The service must not return `200 OK` when it could not calculate the requested statistics because a required dependency failed. It must not silently return partial results unless partial-result behavior is explicitly introduced in a future version.

Errors returned by HEAD have the same status and headers as the corresponding GET error, but no body.

## 6. Dependencies and data flow

For each request, the service:
1. Retrieves the necessary photo records from the existing Photo service.
2. Filters records for the requested photographer, if applicable.
3. Sends location strings to the Location Classification gRPC service in batches.
4. Groups successfully classified photos at the requested geographic level.
5. Calculates counts, distinct photographer counts where applicable, and percentages.
6. Applies pagination and returns the response.

The implementation must use the actual existing Photo and Photographer public API routes and response fields. It must not access their databases directly.

The Photographer service requires the `X-Userinfo` header (Base64-encoded JSON with a `sub` claim) to list photographers. For user requests, APISIX adds it after validating the token. The analytics service calls the Photographer service inside the cluster, without going through the gateway, so it sends its own identity (`SERVICE_IDENTITY`).

If the existing Photo API does not expose the location and photographer association needed for aggregation, the implementation must establish an internal retrieval mechanism without changing the existing public API contracts.

## 7. Configuration, health, and statelessness

- No persistent local database or required persistent cache.
- All aggregation state is temporary and scoped to the request.
- Upstream service addresses and request timeouts are configured through environment variables.
- The service exposes `GET /health` for health checking. It returns `200 OK` when the service process is healthy.
- The service has its own Dockerfile, tests, and Docker Compose entry.
- Failure of a required dependency is reported using the documented error format.

## 8. Design decisions and trade-offs

- Geographic statistics are exposed as read-only resources; therefore, GET and HEAD are appropriate, and POST, PUT, and DELETE are unnecessary.
- `group_by` selects a representation of the same statistics resource rather than introducing separate action-style routes.
- Offset pagination is simple to implement but can produce inconsistent pages if the underlying photo collection changes between requests.
- City groups include country to avoid merging different cities with the same name.
- Classification is delegated to gRPC so the REST service focuses on HTTP semantics, aggregation, pagination, and response formatting.
- Statistics are computed on demand to keep the service stateless and avoid stale persistent aggregates.

## 9. Extension: semantic groups of a photographer's photos

This resource was added after the initial specification. It does not change the two statistics resources above.

`GET /api/v1/photographers/{photographer_id}/semantic-groups` (and `HEAD`) groups the photos of one photographer by the meaning of their title and comment.

- Query parameters: `limit` (1 to 100, default 20) and `offset` (default 0), applied to the groups. `X-Total-Count` gives the total number of groups.
- Errors: same format and codes as the other resources. `503` with code `EMBEDDING_UNAVAILABLE` when the embedding model cannot be loaded.
- Processing: the title and comment of each photo are read from the photo service; each text is embedded with an offline model (`model2vec`, `minishlab/potion-base-8M`) included in the Docker image; a photo joins the most similar group when the cosine similarity reaches `SEMANTIC_SIMILARITY_THRESHOLD` (default 0.4), otherwise it starts a new group. Groups are sorted by size and labelled with the title of their most central photo.
- Photos without title and comment are not grouped: their ids are returned in `undescribed_photo_ids`.
- The service stays stateless: nothing is stored, groups are computed on each request.
- Trade-offs: a small static model keeps the image light (no PyTorch) and the pod within its 512 MiB memory limit, at the cost of lower quality than large models, especially for non-English descriptions.

Example response:

```json
{
  "photographer_id": "alice",
  "total_photos": 5,
  "described_photos": 4,
  "undescribed_photos": 1,
  "undescribed_photo_ids": [3],
  "total_groups": 2,
  "limit": 20,
  "offset": 0,
  "groups": [
    {
      "label": "Sunset on the beach",
      "photo_count": 2,
      "photos": [
        {"photo_id": 0, "title": "Sunset on the beach", "comment": ""},
        {"photo_id": 2, "title": "Waves", "comment": "the sea at sunset"}
      ]
    },
    {
      "label": "City streets",
      "photo_count": 2,
      "photos": [
        {"photo_id": 1, "title": "City streets", "comment": "at night"},
        {"photo_id": 4, "title": "Downtown", "comment": "traffic in the city"}
      ]
    }
  ]
}
```
