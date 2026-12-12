# Moodle AI agent

Download a student's course files from Moodle, index them, and answer questions about them with cited sources.

## Run it

Needs Python 3.12, [uv](https://docs.astral.sh/uv/) and Docker.

1. `.env` in the repo root:
   ```
   OPENROUTER_API_KEY=...     # used for both the chat model and the embeddings
   OPENROUTER_MODEL=...       # chat model slug, e.g. openai/gpt-4o-mini
   ```
2. Start the vector database: `docker compose up -d qdrant`
3. Start the API: `uv run moodle-ai-agent` and open <http://127.0.0.1:8000/docs>
   (change with `API_HOST` / `API_PORT`). Run **one** process only: the Moodle sync and the
   file indexer live inside it.

## Deploy on a VPS (Docker, automatic HTTPS)

`docker compose up -d --build` starts three containers: the app, Qdrant, and Caddy, which gets and
renews a Let's Encrypt certificate by itself. Only Caddy is reachable from outside (ports 80/443).

1. Point a domain's A record at the server. No domain? `<ip-with-dashes>.nip.io` works, e.g. `203-0-113-5.nip.io`.
2. In `.env` next to `docker-compose.yml`:
   ```
   OPENROUTER_API_KEY=...
   OPENROUTER_MODEL=...
   DOMAIN=moodle.example.com
   INVITE_CODE=pick-a-long-secret    # people must send it as invite_code when registering
   ```
3. `docker compose up -d --build`, then open `https://<DOMAIN>/docs`.
   Without `DOMAIN` it serves `https://localhost` with a self-signed certificate (browser warning).

Data lives in Docker volumes: `app_data` (downloaded files), `app_state` (users database and its
**encryption key**: back this one up, without the key stored Moodle passwords cannot be decrypted),
`caddy_data` (certificates). Qdrant data is in `./qdrant_storage`.
Update with `git pull && docker compose up -d --build`; logs with `docker compose logs -f app`.

## Try the whole flow (Swagger UI or PowerShell)

```powershell
$api = "http://127.0.0.1:8000"
$json = @{ email="me@example.com"; app_password="choose-a-password"
           moodle_url="https://moodle.university.edu"
           moodle_login="my-moodle-login"; moodle_pass="my-moodle-password" } | ConvertTo-Json

# 1. Register. Returns at once; the Moodle download and indexing run in the background.
Invoke-RestMethod "$api/auth/register" -Method Post -ContentType "application/json" -Body $json

# 2. Log in
$login = @{ email="me@example.com"; app_password="choose-a-password" } | ConvertTo-Json
$token = (Invoke-RestMethod "$api/auth/login" -Method Post -ContentType "application/json" -Body $login).token
$h = @{ Authorization = "Bearer $token" }

# 3. Follow progress. status: pending -> authenticating -> syncing -> active
#    (action_required = wrong Moodle login/URL, error = sync failed).
#    indexing.remaining counts down to 0 as files become searchable.
Invoke-RestMethod "$api/me" -Headers $h

# 4. Ask. You can already ask while files are still being indexed.
$c = (Invoke-RestMethod "$api/conversations" -Method Post -Headers $h).conversation_id
$q = @{ content = "What courses do I have?" } | ConvertTo-Json
Invoke-RestMethod "$api/conversations/$c/messages" -Method Post -Headers $h -ContentType "application/json" -Body $q
```

The reply has `content` (with `[1]`-style citations) and `sources` (file, page/section, score).
`POST /me/sync` checks Moodle for new files right away; otherwise it happens every 30 minutes.

## Terminal chat instead of HTTP

`uv run python -m moodle_ai_agent.main` — pick a user or register one, then chat.

## Tests

`uv run pytest --deselect src/moodle_ai_agent/tests/integration/agent_invokation_test.py`
(that one calls the real model and needs `OPENROUTER_API_KEY`).

## What gets downloaded and indexed

- Only `.pdf .docx .pptx .html .htm .txt` are downloaded, at most 20 MB per file and 200 MB per
  course (smallest files first). See `moodle/config/data_ingestion_config.yaml`.
- PDFs over 100 pages or 5 MB are treated as textbooks: only the title, the PDF's table of
  contents and the first pages are indexed. See `data_preparation/config/data_preparation_config.yaml`.
- Files are stored in `data/<user id>/`. Secrets (`.env`, `secret.key`, `*.db`) stay out of git.
- Embeddings: `baai/bge-m3` through OpenRouter (about $0.01 per million tokens).
