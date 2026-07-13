# Deployment

Two managed platforms are supported out of the box, both chosen for a low
learning curve (no AWS/IAM/VPC required). Both use the provided `Dockerfile`.

## Environments

| Env | `COMMS_ENV` | LLM | PM bridge | Notes |
| --- | --- | --- | --- | --- |
| Development | `dev` | live | `file` | loads `.env`; writes `data/pm_events.jsonl` |
| Test / CI | `test` | `FakeLLM` (offline) | `noop` | no network, no key |
| Production | `prod` | live | `http` | posts events to the project-management agent |

Required production secrets: `OPENAI_API_KEY`, `COMMS_PM_BRIDGE_URL`, and
(optionally) `COMMS_PM_BRIDGE_TOKEN`.

## Render (recommended)

1. Push this repo to GitHub.
2. In the Render dashboard: **New → Blueprint**, select the repo. Render reads
   [`render.yaml`](../render.yaml).
3. Set the secret env vars marked `sync: false`: `OPENAI_API_KEY`,
   `COMMS_PM_BRIDGE_URL`, `COMMS_PM_BRIDGE_TOKEN`.
4. Deploy. Health check: `GET /health`.

## Railway

1. **New Project → Deploy from GitHub repo.** Railway reads
   [`railway.json`](../railway.json) and builds the `Dockerfile`.
2. Add variables: `COMMS_ENV=prod`, `COMMS_PM_BRIDGE_MODE=http`,
   `COMMS_PM_BRIDGE_URL`, `OPENAI_API_KEY` (+ optional token).
3. Deploy. Health check: `GET /health`.

## Local Docker

```bash
docker build -t communication-agent .
docker run -p 8000:8000 --env-file .env communication-agent
curl localhost:8000/health
```

## CI/CD

`.github/workflows/ci.yml` runs on every push/PR:

- `quality` job: ruff, mypy, offline pytest with coverage (always).
- `live` job: runs the live accuracy suite on `main` **only if** an
  `OPENAI_API_KEY` repo secret is configured (Settings → Secrets → Actions).

Render/Railway `autoDeploy` then ships `main` after CI passes.
