package main

import (
	"bytes"
	"errors"
	"image"
	_ "image/jpeg" // these two imports let image.Decode read JPEG and PNG
	_ "image/png"
	"math"
)

const (
	maxPixels = 40_000_000 // a small file can contain a huge image
	gridSize  = 100        // the colours are read on a grid of 100 x 100 points
)

var errTooLarge = errors.New("the image has too many pixels")

// describe returns the shape, the brightness and the main colour of an image.
func describe(file []byte) ([]string, error) {
	// Read the size first: decoding needs memory for every pixel.
	config, _, err := image.DecodeConfig(bytes.NewReader(file))
	if err != nil {
		return nil, err
	}
	if config.Width*config.Height > maxPixels {
		return nil, errTooLarge
	}
	img, _, err := image.Decode(bytes.NewReader(file))
	if err != nil {
		return nil, err
	}
	light, colour := look(img)
	tags := []string{shape(config.Width, config.Height)}
	if light != "" {
		tags = append(tags, light)
	}
	return append(tags, colour), nil
}

func shape(width, height int) string {
	ratio := float64(width) / float64(height)
	switch {
	case ratio > 1.1:
		return "landscape"
	case ratio < 0.9:
		return "portrait"
	default:
		return "square"
	}
}

// look returns "bright", "dark" or "", then the main colour.
func look(img image.Image) (light, colour string) {
	bounds := img.Bounds()
	stepX, stepY := max(1, bounds.Dx()/gridSize), max(1, bounds.Dy()/gridSize)
	var points, brightness float64
	weights := map[string]float64{}

	for y := bounds.Min.Y; y < bounds.Max.Y; y += stepY {
		for x := bounds.Min.X; x < bounds.Max.X; x += stepX {
			r, g, b, _ := img.At(x, y).RGBA() // 0 to 65535
			hue, saturation, value := hsv(float64(r)/65535, float64(g)/65535, float64(b)/65535)
			points++
			brightness += value
			// Vivid points count more. Grey points have no colour.
			if vivid := saturation * value; vivid > 0.1 {
				weights[colourName(hue)] += vivid
			}
		}
	}

	switch average := brightness / points; {
	case average > 0.7:
		light = "bright"
	case average < 0.3:
		light = "dark"
	}

	best := 0.03 * points // less colour than this: black and white
	colour = "black-and-white"
	for _, name := range colourNames { // fixed order, so the result never changes
		if weights[name] > best {
			best, colour = weights[name], name
		}
	}
	return light, colour
}

var colourNames = []string{"red", "orange", "yellow", "green", "blue", "purple"}

func colourName(hue float64) string {
	switch {
	case hue < 15 || hue >= 330:
		return "red"
	case hue < 45:
		return "orange"
	case hue < 70:
		return "yellow"
	case hue < 165:
		return "green"
	case hue < 260:
		return "blue"
	default:
		return "purple"
	}
}

// hsv converts red, green and blue (0 to 1) to hue (0 to 360), saturation and value (0 to 1).
func hsv(r, g, b float64) (hue, saturation, value float64) {
	value = max(r, g, b)
	spread := value - min(r, g, b)
	if spread == 0 {
		return 0, 0, value
	}
	switch value {
	case r:
		hue = 60 * math.Mod((g-b)/spread+6, 6)
	case g:
		hue = 60 * ((b-r)/spread + 2)
	default:
		hue = 60 * ((r-g)/spread + 4)
	}
	return hue, spread / value, value
}
