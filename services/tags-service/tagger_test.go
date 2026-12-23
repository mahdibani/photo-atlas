package main

import (
	"bytes"
	"context"
	"image"
	"image/color"
	"image/draw"
	"image/jpeg"
	"image/png"
	"net"
	"slices"
	"testing"

	"google.golang.org/grpc"
	"google.golang.org/grpc/codes"
	"google.golang.org/grpc/credentials/insecure"
	"google.golang.org/grpc/status"

	"tags-service/tagspb"
)

func picture(width, height int, c color.Color) image.Image {
	img := image.NewRGBA(image.Rect(0, 0, width, height))
	draw.Draw(img, img.Bounds(), image.NewUniform(c), image.Point{}, draw.Src)
	return img
}

func asPNG(t *testing.T, img image.Image) []byte {
	t.Helper()
	var file bytes.Buffer
	if err := png.Encode(&file, img); err != nil {
		t.Fatal(err)
	}
	return file.Bytes()
}

func TestDescribe(t *testing.T) {
	cases := []struct {
		name string
		img  image.Image
		want []string
	}{
		{"blue sky", picture(300, 200, color.RGBA{80, 150, 240, 255}), []string{"landscape", "bright", "blue"}},
		{"dark red portrait", picture(200, 300, color.RGBA{70, 5, 5, 255}), []string{"portrait", "dark", "red"}},
		{"green square", picture(200, 200, color.RGBA{30, 130, 40, 255}), []string{"square", "green"}},
		{"grey", picture(200, 200, color.Gray{128}), []string{"square", "black-and-white"}},
		{"one pixel", picture(1, 1, color.White), []string{"square", "bright", "black-and-white"}},
	}
	for _, c := range cases {
		t.Run(c.name, func(t *testing.T) {
			got, err := describe(asPNG(t, c.img))
			if err != nil || !slices.Equal(got, c.want) {
				t.Errorf("got %v, %v; want %v", got, err, c.want)
			}
		})
	}
}

func TestDescribeReadsJPEG(t *testing.T) {
	var file bytes.Buffer
	if err := jpeg.Encode(&file, picture(300, 200, color.RGBA{230, 220, 20, 255}), nil); err != nil {
		t.Fatal(err)
	}
	got, err := describe(file.Bytes())
	if want := []string{"landscape", "bright", "yellow"}; err != nil || !slices.Equal(got, want) {
		t.Errorf("got %v, %v; want %v", got, err, want)
	}
}

func TestDescribeRefusesTooManyPixels(t *testing.T) {
	// One bit per pixel: a small file with 49 million pixels.
	huge := image.NewPaletted(image.Rect(0, 0, 7000, 7000), color.Palette{color.Black, color.White})
	if _, err := describe(asPNG(t, huge)); err != errTooLarge {
		t.Errorf("got %v, want %v", err, errTooLarge)
	}
}

// Calls the real server over the network.
func TestServer(t *testing.T) {
	listener, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	s := newServer()
	go s.Serve(listener)
	defer s.Stop()
	address := listener.Addr().String()

	if err := checkHealth(address); err != nil {
		t.Errorf("health: %v", err)
	}
	connection, err := grpc.NewClient(address, grpc.WithTransportCredentials(insecure.NewCredentials()))
	if err != nil {
		t.Fatal(err)
	}
	defer connection.Close()
	client := tagspb.NewTaggerClient(connection)

	response, err := client.TagImage(context.Background(), &tagspb.TagImageRequest{Image: asPNG(t, picture(300, 200, color.White))})
	if want := []string{"landscape", "bright", "black-and-white"}; err != nil || !slices.Equal(response.GetTags(), want) {
		t.Errorf("got %v, %v; want %v", response.GetTags(), err, want)
	}
	// Larger than the default gRPC limit of 4 MB, but not an image.
	for _, file := range [][]byte{nil, make([]byte, 9<<20)} {
		_, err = client.TagImage(context.Background(), &tagspb.TagImageRequest{Image: file})
		if status.Code(err) != codes.InvalidArgument {
			t.Errorf("got %v, want InvalidArgument", err)
		}
	}
}
