# Deployment guide

Everything you need to run Moodle AI Agent on a VPS with HTTPS and connect the browser extension to it.
Follow the steps in order. Plan for about 45 minutes the first time.

**What you end up with**

```
Browser extension ──https──▶ Caddy (80/443, automatic certificate)
                                 └──▶ app (API, Moodle sync, indexer)
                                        └──▶ Qdrant (vector database)
```

Only Caddy is reachable from the internet. The app and Qdrant are not published.

## 0. What you need

| Item | Notes |
|---|---|
| A VPS | Ubuntu 24.04 (or 22.04), 2 vCPU, 2 GB RAM, 25 GB disk is enough for about 10 users |
| A domain | An `A` record pointing at the VPS. No domain? Use `<server-ip-with-dashes>.nip.io`, e.g. `203-0-113-5.nip.io` |
| OpenRouter account | <https://openrouter.ai>: an API key with some credit. It pays for the chat model and the embeddings |
| Chrome or Edge | To load the extension |
| This repository | On GitHub or on your machine |

Cost to expect: embeddings are about $0.01 per million tokens, so indexing one student's courses
costs cents. Chat cost depends on the model you choose in `OPENROUTER_MODEL`.

## 1. Create the server and log in

1. Create an Ubuntu 24.04 VPS at your provider and add your SSH key.
2. Connect: `ssh root@<server-ip>`

## 2. Point the domain at the server

At your DNS provider create an **A record**: `moodle.example.com` → `<server-ip>`.
Check it from your computer (it can take a few minutes):

```bash
nslookup moodle.example.com
```

The answer must show your server's IP. The certificate in step 6 cannot be issued before that works.

## 3. Prepare the server

```bash
apt update && apt upgrade -y
apt install -y ufw git curl unattended-upgrades

# Firewall: SSH, HTTP (certificate challenge), HTTPS
ufw allow OpenSSH
ufw allow 80/tcp
ufw allow 443/tcp
ufw --force enable

# Docker (official installer)
curl -fsSL https://get.docker.com | sh
docker --version && docker compose version
```

Docker starts automatically on boot, and the containers use `restart: unless-stopped`, so the
app comes back after a reboot.

## 4. Get the code

```bash
cd /opt
git clone https://github.com/HELLRAISER3/moodle_ai_agent.git
cd moodle_ai_agent
```

Private repository? Create a [deploy key](https://docs.github.com/en/authentication/connecting-to-github-with-ssh/managing-deploy-keys)
or use a personal access token in the clone URL. Without Git, copy the folder from your computer:
`scp -r moodle_ai_agent root@<server-ip>:/opt/` (do not copy `.venv`, `data`, or `*.db`).

## 5. Configure

Create `/opt/moodle_ai_agent/.env`:

```bash
nano .env
```

```ini
OPENROUTER_API_KEY=sk-or-...            # from openrouter.ai/keys
OPENROUTER_MODEL=openai/gpt-4o-mini     # any chat model slug from openrouter.ai/models
DOMAIN=moodle.example.com               # your domain from step 2
INVITE_CODE=                            # see below
```

Generate an invite code and paste it after `INVITE_CODE=`:

```bash
openssl rand -base64 18
```

Without `INVITE_CODE`, anyone who finds your server can register and make it download Moodle files
and spend your OpenRouter credit. Give the code only to people you want to let in.
`.env` is ignored by Git and never copied into the Docker image.

## 6. Start everything

```bash
docker compose up -d --build
```

The first build takes 5 to 10 minutes. Then check:

```bash
docker compose ps                # app, qdrant, caddy: all "running", app "healthy" after ~1 minute
docker compose logs -f app       # Ctrl+C to leave; look for "Application started."
curl https://moodle.example.com/health
```

The last command must print `{"status":"ok"}`. Caddy requests the certificate on the first visit;
if it fails, see the troubleshooting table. The interactive API docs are at `https://moodle.example.com/docs`.

## 7. Point the extension at your server

On your computer, in the repository's `extension` folder:

1. `config.js`: set the address.
   ```js
   export const DEFAULT_SERVER = "https://moodle.example.com";
   ```
2. `manifest.json`: replace the two host permission lines with your domain.
   ```json
   "host_permissions": ["https://moodle.example.com/*"]
   ```
   (and delete the `optional_host_permissions` line). A mismatch between this and `DEFAULT_SERVER`
   is the most common reason for "Can't reach the server".
3. Load it: open `chrome://extensions`, enable **Developer mode**, click **Load unpacked**, choose
   the `extension` folder. Pin the extension and click its icon to open the side panel.

## 8. First run

1. In the extension click **Create account**. Enter your email, a password, your Moodle address
   (for example `https://moodle.university.edu`), your Moodle login and password, and the invite code.
2. The setup screen shows the steps: connecting to Moodle, downloading files, indexing.
   You can click **Start chatting now** once downloading is done; answers improve as indexing finishes.
   The first sync of a big Moodle can take several minutes.
3. Ask: "What courses do I have?" Open **Settings** (the gear) to sync new files on demand,
   change your Moodle details, or log out.

Moodle limits: the account must log in with a normal username and password, and the Moodle site must
have its mobile web service enabled (most do). Sites that only allow single sign-on (Google or
Microsoft login) are not supported.

## 9. Share it with other users

- **Quick:** send people the `extension` folder (zip it, see below) and the invite code; they use
  Load unpacked.
- **Chrome Web Store:** better for non-technical users. Create a developer account ($5 one-time) at
  <https://chrome.google.com/webstore/devconsole>, upload the zip, set visibility to **Unlisted** if you
  don't want public search results, and provide a privacy policy page that states what is collected:
  email, Moodle login (stored encrypted), and the questions asked. The extension ships with its own
  fonts and artwork (SHARD wordmark, crystals, gem icon), so it makes no requests except to your server.

Create the zip on Windows (PowerShell, from the `extension` folder):

```powershell
Compress-Archive -Path manifest.json,*.js,*.html,*.css,icons,fonts,assets -DestinationPath ..\moodle-ai-agent-extension.zip
```

## 10. Operating it

```bash
cd /opt/moodle_ai_agent
docker compose logs -f app            # live logs
docker compose restart app            # restart only the app
docker compose ps                     # status
docker stats --no-stream              # memory and CPU
df -h                                 # disk usage (downloaded files grow in the app_data volume)
```

**Update to a new version**

```bash
git pull
docker compose up -d --build
```

Users, conversations and indexed files are kept. If a re-index is needed (new embedding model or
indexing rules), the app queues it by itself on startup.

**Back up** (do this regularly; the encryption key is critical)

```bash
mkdir -p ~/backups && cd /opt/moodle_ai_agent
# Users, conversations, jobs and the key that decrypts stored Moodle passwords
docker compose exec -T app tar czf - -C /app/state . > ~/backups/state-$(date +%F).tgz
# Search index
docker compose stop qdrant && tar czf ~/backups/qdrant-$(date +%F).tgz qdrant_storage && docker compose start qdrant
```

Without the key in `state`, stored Moodle passwords cannot be decrypted and users would have to
re-enter them. Copy the backups off the server.

**Restore state**

```bash
docker compose exec -T app tar xzf - -C /app/state < ~/backups/state-YYYY-MM-DD.tgz
docker compose restart app
```

**Change the chat model:** edit `OPENROUTER_MODEL` in `.env`, then `docker compose up -d`.

## 11. Security checklist

- [ ] `INVITE_CODE` is set and kept private.
- [ ] SSH uses keys only: set `PasswordAuthentication no` in `/etc/ssh/sshd_config`, then `systemctl restart ssh`.
- [ ] Firewall allows only ports 22, 80, 443 (`ufw status`).
- [ ] Backups run and are stored off the server.
- [ ] `.env` is readable only by you: `chmod 600 .env`.
- [ ] Not enabled on purpose: rate limiting on login and chat. For more than a small group, add limits
  (for example in Caddy) before opening registration.

## 12. Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `curl .../health` fails or the browser shows a certificate error | DNS does not point at the server yet, or ports 80/443 are closed. Check `nslookup`, `ufw status`, then `docker compose logs caddy` |
| `502 Bad Gateway` right after start | The app is still starting (it waits for Qdrant, up to ~60 s). Wait and retry; `docker compose logs app` |
| App exits immediately | `docker compose logs app`. A missing `OPENROUTER_API_KEY` or `OPENROUTER_MODEL` in `.env` stops it with a clear message |
| Extension: "Can't reach the server" | `DEFAULT_SERVER` and `host_permissions` in the extension do not match the domain, or the extension was not reloaded after editing (click reload on `chrome://extensions`) |
| Extension: "The server is out of date…" | The server runs older code than the extension. `git pull && docker compose up -d --build` |
| "Moodle didn't accept these details" | Wrong address, login or password, or the Moodle uses single sign-on. Fix it in the setup screen or in Settings |
| Indexing stays at 0 or errors | `docker compose logs app`. A 401 or 402 from OpenRouter means a bad key or no credit |
| A few files show as failed | Moodle sometimes returns an error page instead of the file; they are skipped and retried automatically |
| Disk filling up | Downloaded files live in the `app_data` volume. Lower `max_course_mb` in `src/moodle_ai_agent/moodle/config/data_ingestion_config.yaml`, rebuild |
| Answers say the materials don't cover something that is in them | Check Settings: files may still be indexing, or the file type is not supported (PDF, DOCX, PPTX, HTML, TXT only). Textbooks over 100 pages or 5 MB are only indexed by title and table of contents |

## Local development

```bash
docker compose up -d qdrant        # only the database
uv sync
uv run moodle-ai-agent             # API on http://127.0.0.1:8000, docs at /docs
```

The extension's default `DEFAULT_SERVER` is `http://127.0.0.1:8000`, so it works against this
without changes. Tests: `uv run pytest --deselect src/moodle_ai_agent/tests/integration/agent_invokation_test.py`
and `node extension/markdown.test.mjs`.
