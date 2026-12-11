# Backend

## Run

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
```

Load the values from `.env` into your shell, then start from `backend_new`:

```bash
python app.py
```

The service listens on `http://127.0.0.1:5001` by default. Verify startup with:

```bash
curl http://127.0.0.1:5001/api/v1/health
```

Neo4j is required for OC and world persistence. `DEEPSEEK_API_KEY` is required
only for AI generation requests. ComfyUI and image serving are optional.

See [API.md](API.md) for the frontend contract.
