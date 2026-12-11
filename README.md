# Async httpbin gateway

Async gateway that proxies four routes to httpbin.

## Requirements

- Docker with Compose, for running the stack
- Python 3.12+, for running tests locally

## Run

```bash
docker compose up --build
```

Gateway: <http://localhost:8000>. httpbin stays on the Compose network and is not published.

## Test

```bash
pip install -e ".[dev]"
pytest
ruff check .
```

Tests use a mocked upstream and need no network.

## Configuration

Set variables in the environment. `.env.sample` lists all of them. Compose already sets the defaults, so a fresh clone starts without a `.env` file.

| Variable | Default | Notes |
|---|---|---|
| UPSTREAM_BASE_URL | http://httpbin:80 | No trailing slash |
| PORT | 8000 | 1 to 65535 |
| UPSTREAM_TIMEOUT_CONNECT | 3 | Seconds, above 0 |
| UPSTREAM_TIMEOUT_READ | 10 | Seconds, above 0. Applies between stream chunks |
| UPSTREAM_TIMEOUT_WRITE | 10 | Seconds, above 0 |
| UPSTREAM_TIMEOUT_POOL | 5 | Seconds, above 0 |
| STREAM_MAX_BYTES | 10485760 | 0 or more |
| POST_MAX_BYTES | 1048576 | Above 0 |
| USER_AGENT | async-gateway | Only header sent upstream |

Invalid values stop the process at startup.

## Endpoints

### GET /health

Process liveness. Does not call httpbin.

```bash
curl -s http://localhost:8000/health
```

```json
{"status": "ok"}
```

### GET /get

Forwards the query string, repeated keys included, and adds `patched`. Other httpbin fields stay.

```bash
curl -s "http://localhost:8000/get?foo=bar"
```

```json
{"args": {"foo": "bar"}, "patched": true}
```

### POST /post

Forwards the raw JSON body. `form` is the parsed body, `origin` comes from httpbin. The address below is an example.

```bash
curl -s -X POST http://localhost:8000/post -H "content-type: application/json" -d '{"foo":"bar"}'
```

```json
{"form": {"foo": "bar"}, "origin": "203.0.113.7"}
```

### GET /html

Returns the httpbin page with the whole word `so` replaced by `#so#`. Case-sensitive: `also`, `sonnet` and `So` stay as they are.

```bash
curl -s http://localhost:8000/html
```

### GET /stream/{n}

Streams `n` random bytes without buffering. `n` is an integer from 0 to `STREAM_MAX_BYTES`.

```bash
curl -N http://localhost:8000/stream/64
```

`-N` prints bytes before the body ends. If the client disconnects, the upstream connection is closed.

## Errors

Every error has the form `{"detail": "<message>"}`.

| Condition | Status |
|---|---|
| Upstream timeout | 504 |
| Connection failure or upstream 5xx | 502 |
| Upstream 4xx | same code |
| Invalid or empty JSON | 422 |
| POST body over `POST_MAX_BYTES` | 413 |
| Stream `n` not an integer or out of range | 422 |

Upstream error bodies are never passed to the client.

## Project layout

```text
app/
  main.py          app factory and lifespan
  config.py        Settings
  client.py        shared httpx client
  upstream.py      upstream calls
  errors.py        error table
  models.py        response models
  operations/      registry and one module per endpoint
tests/
```

## Adding an endpoint

Add a module in `app/operations` and mark the class with `@operation`. The package imports it, so no route list needs editing. Upstream calls stay in `app/upstream.py`. The error table stays in `app/errors.py`.
