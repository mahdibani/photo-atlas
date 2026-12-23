FROM golang:1.24-alpine AS source
WORKDIR /src
RUN apk add --no-cache protobuf protobuf-dev && \
    go install google.golang.org/protobuf/cmd/protoc-gen-go@v1.36.6 && \
    go install google.golang.org/grpc/cmd/protoc-gen-go-grpc@v1.5.1
COPY go.mod go.sum ./
RUN go mod download
COPY proto/ ./proto/
RUN protoc -I proto --go_out=. --go_opt=module=tags-service \
    --go-grpc_out=. --go-grpc_opt=module=tags-service proto/tags.proto
COPY *.go ./

FROM source AS test
CMD ["go", "test", "./..."]

FROM source AS build
RUN CGO_ENABLED=0 go build -trimpath -ldflags="-s -w" -o /tags-service .

# Only the program: no shell, no package manager, not root.
FROM gcr.io/distroless/static-debian12:nonroot AS production
COPY --from=build /tags-service /tags-service
EXPOSE 50051
HEALTHCHECK --interval=10s --timeout=5s --start-period=5s --retries=3 CMD ["/tags-service", "-check"]
ENTRYPOINT ["/tags-service"]
