"""Docker health check script for the Location Classification gRPC service."""

import os
import sys

import grpc

import location_pb2
import location_pb2_grpc


def main() -> int:
    port = os.getenv("GRPC_PORT", "50052")
    target = f"localhost:{port}"
    try:
        with grpc.insecure_channel(target) as channel:
            stub = location_pb2_grpc.LocationClassifierStub(channel)
            resp = stub.CheckHealth(location_pb2.HealthCheckRequest(), timeout=3.0)
            return 0 if resp.ready else 1
    except grpc.RpcError:
        return 1


if __name__ == "__main__":
    sys.exit(main())
