# Kafka DLQ Console

Self-hosted dead-letter triage, repair, and tracked replay for Apache Kafka, AWS MSK, and Redpanda. The console runs inside the customer VPC with Docker Compose. It does not phone home and it stays off the 24/7 produce/consume hot path.

## Architecture

```
                 +---------------------------+
 Browser  -----> | DLQ Console (Django+SPA)  |
                 |  auth, license, audit     |
                 +-------------+-------------+
                               |
               read-only       | produce repaired copy
               consumer        v
                 +---------------------------+
                 | Kafka / MSK / Redpanda    |
                 |  orders.DLT  -->  orders  |
                 +---------------------------+
                               |
                               v
                 +---------------------------+
                 | PostgreSQL (or SQLite)    |
                 | clusters, repairs, replay |
                 | dedup keys, audit log     |
                 +---------------------------+
```

Runtime pieces:

- `apps.clusters` stores broker connections and encrypts credentials with Fernet.
- `apps.triage` scans DLQ topics with a read-only consumer (`enable.auto.commit=false`) and groups messages by Spring Kafka DLT headers, Spring `@RetryableTopic` headers, Kafka Connect error headers, or generic fallbacks.
- `apps.replay` previews and executes replay, writes `x-dlq-replay-count`, rate-limits produce, and blocks duplicate `(cluster, topic, partition, offset)` unless forced with a reason.
- `apps.audit` stores actor, timestamp, source offset, target topic, and a payload-free diff summary.
- `apps.licensing` verifies Ed25519 licenses offline. Community mode is the default.

## Security model

- Session authentication with CSRF on mutating API calls.
- Broker passwords and optional CA material encrypted at rest. API responses only expose `has_password` / `has_username`.
- Logs redact password, secret, and payload fields. Audit records never store message bodies.
- Request size limits, JSON-only parsers, topic/bootstrap validation, CSP, `X-Frame-Options: DENY`, and nosniff headers.
- Containers run as a non-root user. License private keys are not copied into the image.
- Health: `GET /api/health/` and `GET /api/ready/`.

## Quick start

Local trial with the published image. This uses SQLite and is meant for a local trial:

```bash
docker run -p 8080:8080 ghcr.io/benezes/kafka-dlq-console:latest
```

Open `http://localhost:8080` and sign in with `admin` / `ChangeMeNow!123`. Change the admin password, Django secret, database password, and `DLQ_CONSOLE_ENCRYPTION_KEY` before any shared environment.

Postgres with the published image:

```bash
docker compose -f docker-compose.quickstart.yml up
```

Build from source:

```bash
cp .env.example .env
docker compose up --build
```

SQLite fallback for a single-node trial:

```bash
docker compose -f docker-compose.sqlite.yml up --build
```

Local development:

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r backend/requirements-dev.txt
cd backend
DJANGO_DEBUG=true DJANGO_SECRET_KEY=dev DLQ_CONSOLE_ENCRYPTION_KEY=dev-key DLQ_CONSOLE_ADMIN_PASSWORD=AdminPassw0rd! python manage.py migrate
DJANGO_DEBUG=true DLQ_CONSOLE_ADMIN_PASSWORD=AdminPassw0rd! python manage.py bootstrap_admin
DJANGO_DEBUG=true python manage.py runserver
cd ../frontend && npm install && npm run dev
```

## Replay behavior

- Keys, values, and headers are replayed as raw bytes. Avro, Protobuf, and other binary payloads are read-only in the console and replay as-is. Repairs apply to UTF-8 payloads.
- A replay to the original topic goes to the original partition when it exists. Otherwise the key picks the partition and the dry-run says so.
- `kafka_dlt-*`, `kafka_exception-*`, `kafka_original-*`, `__connect.errors.*`, and `retry_topic-*` headers are removed unless "Keep DLQ headers" is on. Each cluster can list extra names or `prefix*` patterns, which apply even with "Keep DLQ headers".
- Keyed messages are blocked when the original partition holds a newer record with the same key. The check is a bounded read without a consumer group. It reports unknown when retention has passed the original offset or a limit is reached.
- "Replay 1 first" sends one message. "Verify replay" rescans the DLQ from the replay onward and compares committed consumer group offsets. "Processed" means a group committed past the record and it is not back in the DLQ. A record still waiting in a Spring retry topic counts as processed until it returns.
- "Fix group" applies `set`, `rename`, `remove`, and `cast` to JSON objects and stores repaired copies.

| Setting | Default | Purpose |
| --- | --- | --- |
| `DLQ_CONSOLE_NEWER_STATE_MAX_MESSAGES` | 50000 | Records read per newer-state check |
| `DLQ_CONSOLE_NEWER_STATE_TIMEOUT_SEC` | 10 | Time limit per newer-state check |
| `DLQ_CONSOLE_MAX_GROUP_REPAIR` | 1000 | Messages per group fix |
| `DLQ_CONSOLE_REPLAY_RATE_PER_SEC` | 10 | Produce rate. Batch size divided by rate must stay under the 300 second worker timeout |

## License

Community Free: 1 cluster, 1 active DLQ topic, 50 successful replays per day.

Issue a Team/Growth key on a trusted machine. Keep `scripts/keys/private.pem` off the runtime host.

```bash
python scripts/generate_license.py init-keys
python scripts/generate_license.py issue --plan team --customer acme --days 365
```

Install the key from the License page or set `DLQ_CONSOLE_LICENSE_KEY`.

## Tests

```bash
cd backend && DJANGO_DEBUG=true pytest
cd frontend && npm test
```

Live customer simulation against a local broker:

```bash
python scripts/qa_live.py
```
