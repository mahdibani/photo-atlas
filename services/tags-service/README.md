# tags-service

A small gRPC service, written in Go, that describes an image with a few words. The contract is in [`proto/tags.proto`](proto/tags.proto).

| Tag | Values |
|---|---|
| Shape | `landscape`, `portrait`, `square` |
| Brightness | `bright`, `dark`, or nothing |
| Main colour | `red`, `orange`, `yellow`, `green`, `blue`, `purple`, `black-and-white` |

It reads the colours of the image on a grid of 100 x 100 points: no model and no external service. It refuses files that are not JPEG or PNG, and images with more than 40 million pixels.

The production image contains only the program, about 21 MB. It has no shell, so the program checks its own health with `-check`.

## Run the tests

```bash
docker build --target test -t tags-test .
docker run --rm tags-test
```
