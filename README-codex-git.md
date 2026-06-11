# Codex Home Sync

This branch tracks the safe, reusable parts of this Codex home directory.

The full `~/.codex` folder contains authentication, browser sessions, logs,
SQLite state, generated media, caches, and conversation history. Those files
are intentionally excluded by `.gitignore`.

Tracked by default:

- `config.toml`
- `custom_model_catalog.json`
- `deepseek_responses_proxy.py`
- personal skills under `skills/`

Never commit:

- `auth.json`
- `sessions/`, `archived_sessions/`, `history.jsonl`, `session_index.jsonl`
- `browser/`, `cache/`, `.tmp/`, `tmp/`, `plugins/cache/`
- `*.sqlite`, `*.sqlite-shm`, `*.sqlite-wal`
- private SSH keys, tokens, cookies, or browser profiles
