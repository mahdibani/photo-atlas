"""gRPC server for the Location Classification service."""

import asyncio
import logging
import signal
from typing import Optional

import grpc

from classifier import (
    ClassificationOutcome,
    DatasetUnavailableError,
    LocationDataset,
)
from config import Settings, settings
import location_pb2
import location_pb2_grpc

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

_STATUS_MAP = {
    ClassificationOutcome.CLASSIFIED: location_pb2.CLASSIFIED,
    ClassificationOutcome.AMBIGUOUS: location_pb2.AMBIGUOUS,
    ClassificationOutcome.UNRESOLVED: location_pb2.UNRESOLVED,
}


class LocationClassifierServicer(location_pb2_grpc.LocationClassifierServicer):
    """Implements the LocationClassifier gRPC service."""

    def __init__(self, svc_settings: Settings) -> None:
        self._settings = svc_settings
        self._dataset: Optional[LocationDataset] = None
        self._dataset_error: Optional[str] = None
        self._active_requests = 0
        self._load_dataset()

    def _load_dataset(self) -> None:
        try:
            self._dataset = LocationDataset(self._settings.country_aliases_path)
            self._dataset_error = None
            logger.info(
                "Loaded GeoNames dataset with country aliases from %s",
                self._settings.country_aliases_path,
            )
        except DatasetUnavailableError as exc:
            self._dataset = None
            self._dataset_error = str(exc)
            logger.error("Geographic dataset unavailable: %s", exc)

    async def ClassifyLocations(
        self,
        request: location_pb2.ClassifyLocationsRequest,
        context: grpc.aio.ServicerContext,
    ) -> location_pb2.ClassifyLocationsResponse:
        if len(request.locations) > self._settings.max_batch_size:
            await context.abort(
                grpc.StatusCode.INVALID_ARGUMENT,
                f"Batch size {len(request.locations)} exceeds maximum of {self._settings.max_batch_size}.",
            )

        for idx, loc in enumerate(request.locations):
            if len(loc.encode("utf-8")) > self._settings.max_location_bytes:
                await context.abort(
                    grpc.StatusCode.INVALID_ARGUMENT,
                    f"Location at index {idx} exceeds maximum of {self._settings.max_location_bytes} UTF-8 bytes.",
                )

        if self._dataset is None:
            await context.abort(
                grpc.StatusCode.UNAVAILABLE,
                self._dataset_error or "Geographic dataset is unavailable.",
            )

        if self._active_requests >= self._settings.max_concurrent_requests:
            await context.abort(
                grpc.StatusCode.RESOURCE_EXHAUSTED,
                "Maximum concurrent classification requests reached.",
            )

        self._active_requests += 1
        try:
            results = []
            for raw_loc in request.locations:
                res = self._dataset.classify(raw_loc)
                results.append(
                    location_pb2.LocationClassification(
                        original=res.original,
                        city=res.city,
                        country=res.country,
                        continent=res.continent,
                        status=_STATUS_MAP[res.status],
                    )
                )
            return location_pb2.ClassifyLocationsResponse(results=results)
        except grpc.RpcError:
            raise
        except Exception as exc:
            logger.exception("Unexpected error classifying locations")
            await context.abort(
                grpc.StatusCode.INTERNAL,
                f"Unexpected classification error: {exc}",
            )
        finally:
            self._active_requests -= 1

    async def CheckHealth(
        self,
        request: location_pb2.HealthCheckRequest,
        context: grpc.aio.ServicerContext,
    ) -> location_pb2.HealthCheckResponse:
        # Spec: ready = true only when the dataset is loaded, otherwise ready = false.
        return location_pb2.HealthCheckResponse(ready=self._dataset is not None)


async def serve(svc_settings: Settings = settings) -> None:
    """Start and run the gRPC server until interrupted."""
    server = grpc.aio.server()
    location_pb2_grpc.add_LocationClassifierServicer_to_server(
        LocationClassifierServicer(svc_settings),
        server,
    )
    listen_addr = f"[::]:{svc_settings.grpc_port}"
    server.add_insecure_port(listen_addr)
    await server.start()
    logger.info("LocationClassifier gRPC server listening on %s", listen_addr)

    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop_event.set)
        except NotImplementedError:
            pass

    await stop_event.wait()
    await server.stop(grace=5)


if __name__ == "__main__":
    asyncio.run(serve())
