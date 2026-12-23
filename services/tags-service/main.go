// tags-service describes an image with a few words, over gRPC.
package main

import (
	"context"
	"flag"
	"log"
	"net"
	"os"
	"os/signal"
	"syscall"
	"time"

	"google.golang.org/grpc"
	"google.golang.org/grpc/codes"
	"google.golang.org/grpc/credentials/insecure"
	"google.golang.org/grpc/health"
	healthpb "google.golang.org/grpc/health/grpc_health_v1"
	"google.golang.org/grpc/status"

	"tags-service/tagspb"
)

const maxMessageBytes = 11 << 20 // a file of 10 MB, plus a margin

type server struct {
	tagspb.UnimplementedTaggerServer
}

func (server) TagImage(_ context.Context, request *tagspb.TagImageRequest) (*tagspb.TagImageResponse, error) {
	tags, err := describe(request.GetImage())
	if err != nil {
		return nil, status.Errorf(codes.InvalidArgument, "cannot read the image: %v", err)
	}
	return &tagspb.TagImageResponse{Tags: tags}, nil
}

func newServer() *grpc.Server {
	s := grpc.NewServer(grpc.MaxRecvMsgSize(maxMessageBytes))
	tagspb.RegisterTaggerServer(s, server{})
	healthpb.RegisterHealthServer(s, health.NewServer()) // standard health service
	return s
}

func main() {
	port := os.Getenv("GRPC_PORT")
	if port == "" {
		port = "50051"
	}
	check := flag.Bool("check", false, "ask the running server if it is healthy, then exit")
	flag.Parse()
	if *check {
		if err := checkHealth("localhost:" + port); err != nil {
			log.Fatal(err)
		}
		return
	}

	listener, err := net.Listen("tcp", ":"+port)
	if err != nil {
		log.Fatal(err)
	}
	s := newServer()

	// Docker and Kubernetes send SIGTERM: finish the current requests, then stop.
	stop, cancel := signal.NotifyContext(context.Background(), syscall.SIGTERM, os.Interrupt)
	defer cancel()
	go func() {
		<-stop.Done()
		s.GracefulStop()
	}()

	log.Printf("listening on port %s", port)
	if err := s.Serve(listener); err != nil {
		log.Fatal(err)
	}
}

// checkHealth is used by the container health check: the image has no shell and no curl.
func checkHealth(address string) error {
	connection, err := grpc.NewClient(address, grpc.WithTransportCredentials(insecure.NewCredentials()))
	if err != nil {
		return err
	}
	defer connection.Close()
	ctx, cancel := context.WithTimeout(context.Background(), 3*time.Second)
	defer cancel()
	_, err = healthpb.NewHealthClient(connection).Check(ctx, &healthpb.HealthCheckRequest{})
	return err
}
