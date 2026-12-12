# Decisions

## Decisions

- One shared httpx client per process. Each endpoint is an operation module registered with a decorator. Importing the package discovers new modules. Routes do not share a hand-edited list.
- URL, timeouts, stream ceiling, and User-Agent come from the environment. .env.sample lists them. Compose points the gateway at http://httpbin:80.
- GET /get adds patched: true and keeps the rest of the upstream JSON. The payload is validated with GetResult before it is returned.
- POST /post forwards the raw body. form is the JSON we sent, typed as a JSON value, and origin comes from httpbin. httpbin puts JSON on json and leaves form empty. Operation instances keep no request data, so repeating a GET has no second effect. Stream bytes may still differ between calls.
- GET /html replaces the word \bso\b with #so#.
- GET /stream/{n} streams. A client disconnect closes the upstream body. n is an integer from 0 through STREAM_MAX_BYTES.
- Timeout is 504. Connection failures and upstream 5xx are 502. Upstream 4xx is returned as-is. Exception types sit in an ordered table. Logs record the exception class and the status, not the body.
- POST bodies over POST_MAX_BYTES are rejected with 413. Stream n above STREAM_MAX_BYTES is 422. Both limits come from the environment.
- GET /health is process liveness. It does not call httpbin, so a down upstream does not restart the gateway.

## Left out

- No database in this delivery. The gateway stores nothing across restarts. A later audit log or idempotency store would be a Postgres service in this Compose file, Alembic revisions, and DATABASE_URL from the environment, with no password default in code. Operations keep their current signature; the store would live on app.state.
- No retry and no request id. The optional item is closing the upstream stream when the client disconnects. Retry would be safe only for GET /get and GET /html.

## Production

- A smaller httpbin image, metrics, and a deadline for the whole stream rather than only the gap between chunks.

## Time

3 hours.
