# Location Classification — gRPC Specification

## 1. Purpose and integration

The Location Classification service converts raw photo location strings into structured geographic information: city, country, and continent.

It is called by the Photo Location Analytics REST service, which uses the results to compute global and per-photographer statistics.

The service performs batch classification, is stateless, and is independently deployable. It uses a documented offline geographic dataset rather than requiring a remote geocoding API.

## 2. Protocol and service definition

- Protocol: gRPC over HTTP/2.
- Serialization: Protocol Buffers version 3.
- Package: `location.v1`.
- Service: `LocationClassifier`.
- RPCs: unary `ClassifyLocations` and unary `CheckHealth`.
- The response preserves input order and includes one result for every input location.

## 3. Protocol Buffer contract

The contract is defined in `location.proto`:

```protobuf
syntax = "proto3";

package location.v1;

// Classifies raw geographic location strings into structured
// city, country, and continent information.
service LocationClassifier {
  // Classifies a batch of location strings.
  // Returns one result per input, preserving input order.
  // Individual ambiguous or unresolved locations do not fail the RPC.
  rpc ClassifyLocations(ClassifyLocationsRequest)
      returns (ClassifyLocationsResponse);

  // Reports whether the service is ready to classify locations.
  rpc CheckHealth(HealthCheckRequest)
      returns (HealthCheckResponse);
}

// Request containing the location strings to classify.
message ClassifyLocationsRequest {
  // Raw location strings, for example "Paris, France".
  // The request supports at most 1000 locations.
  // Each string must be at most 256 UTF-8 bytes.
  repeated string locations = 1;
}

// Response containing classifications in the same order as the request.
message ClassifyLocationsResponse {
  // One classification result for every input location.
  repeated LocationClassification results = 1;
}

// Structured geographic information for one input location.
message LocationClassification {
  // Original input string, unchanged.
  string original = 1;

  // Identified city, or empty if unavailable.
  string city = 2;

  // Identified country, or empty if unavailable.
  string country = 3;

  // Identified continent, or empty if unavailable.
  string continent = 4;

  // Indicates whether the location was classified successfully.
  ClassificationStatus status = 5;
}

// Outcome of classifying an individual location.
enum ClassificationStatus {
  // Default protobuf value; must not represent a successful classification.
  CLASSIFICATION_STATUS_UNSPECIFIED = 0;

  // The location was identified sufficiently to populate geographic fields.
  CLASSIFIED = 1;

  // Multiple plausible locations remain and cannot be distinguished reliably.
  AMBIGUOUS = 2;

  // No suitable geographic match was found.
  UNRESOLVED = 3;
}

// Empty request for the health check.
message HealthCheckRequest {}

// Readiness status of the service.
message HealthCheckResponse {
  // True if the service can accept classification requests
  // and its required geographic lookup resource is available.
  bool ready = 1;
}
```

## 4. RPC behavior

### 4.1 ClassifyLocations

**Type:** Unary RPC.

**Request:** `ClassifyLocationsRequest`.

**Response:** `ClassifyLocationsResponse`.

Example input:

```json
{
  "locations": [
    "Paris, France",
    "Tunis, Tunisia",
    "Tokyo, Japan",
    "Springfield",
    "Unknown place"
  ]
}
```

Example output:

```json
{
  "results": [
    {
      "original": "Paris, France",
      "city": "Paris",
      "country": "France",
      "continent": "Europe",
      "status": "CLASSIFIED"
    },
    {
      "original": "Tunis, Tunisia",
      "city": "Tunis",
      "country": "Tunisia",
      "continent": "Africa",
      "status": "CLASSIFIED"
    },
    {
      "original": "Tokyo, Japan",
      "city": "Tokyo",
      "country": "Japan",
      "continent": "Asia",
      "status": "CLASSIFIED"
    },
    {
      "original": "Springfield",
      "city": "",
      "country": "",
      "continent": "",
      "status": "AMBIGUOUS"
    },
    {
      "original": "Unknown place",
      "city": "",
      "country": "",
      "continent": "",
      "status": "UNRESOLVED"
    }
  ]
}
```

The examples illustrate the response contract. Actual results must be supported by the configured geographic dataset.

Classification rules:
- Return exactly one result for each input, in the original order.
- Preserve the original string in `original`.
- Use `CLASSIFIED` only when the available evidence supports the returned geographic fields.
- Use `AMBIGUOUS` when multiple plausible locations cannot be distinguished reliably.
- Use `UNRESOLVED` when no suitable match exists.
- Empty strings represent unavailable geographic fields.
- A single unresolved or ambiguous input must not fail the entire batch.
- Use one documented continent naming convention consistently.
- Do not invent city, country, or continent values.

**gRPC status codes**

- `INVALID_ARGUMENT`: the batch exceeds 1000 entries, or any input string exceeds 256 UTF-8 bytes.
- `RESOURCE_EXHAUSTED`: the service cannot accept more work because of configured resource limits.
- `UNAVAILABLE`: the required geographic dataset cannot be accessed or the service cannot currently accept requests.
- `DEADLINE_EXCEEDED`: the request deadline expires before processing completes.
- `INTERNAL`: an unexpected internal failure occurs.

An empty batch is valid and returns an empty `results` list.

### 4.2 CheckHealth

**Type:** Unary RPC.

**Request:** `HealthCheckRequest`, with no fields.

**Response:** `HealthCheckResponse`.

Returns `ready = true` when the service is able to process classification requests and its required geographic lookup resource is available. Otherwise, returns `ready = false`.

The health RPC returns `UNAVAILABLE` if the service cannot perform the health check because of a failure that prevents it from reporting readiness.

## 5. Geographic lookup and configuration

- Use a documented offline geographic dataset or library that supports city, country, and continent identification.
- Document the dataset's name, version, and any limitations.
- Configure the dataset location and gRPC listening port through environment variables.
- Do not require a remote geocoding API.
- Do not persist individual requests or classification results.
- Do not resolve ambiguous locations arbitrarily.
- Normalize whitespace and capitalization for matching where appropriate, without changing the `original` field.

## 6. Deployment and testing

- The service has its own source directory under `src/`, Dockerfile, and automated tests.
- It is included in `docker-compose.yml` and starts with the complete application.
- The service exposes a health check suitable for Docker Compose.
- Tests cover successful classification, empty batches, ambiguous locations, unresolved locations, invalid batch sizes, oversized strings, unavailable lookup resources, and health-check behavior.
- The REST service's gRPC client must handle documented status codes and apply a configured deadline.

## 7. Why gRPC?

Location classification is an internal, typed service operation that accepts batches of strings and returns structured records. Protocol Buffers provide an explicit contract, and gRPC supports efficient batch calls between independently deployed services.

The REST service is better suited to HTTP clients requesting statistical resources, with standard GET and HEAD semantics, query parameters, pagination, status codes, and JSON representations. The gRPC service focuses on classification rather than exposing another public HTTP API.

## 8. Design decisions and trade-offs

- Batch processing reduces network calls when analyzing many photos.
- The service returns per-location statuses instead of failing a whole batch because one location is ambiguous.
- An offline dataset avoids network dependencies and API rate limits but adds a dataset setup and maintenance requirement.
- The service is stateless and does not maintain a database or persistent result cache.
- Geographic classification is limited by the completeness and accuracy of the selected dataset.
