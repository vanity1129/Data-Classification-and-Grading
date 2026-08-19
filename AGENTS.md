# Data Security Repository

## Scripts

- `run_all.py` — Run outline parsing, text extraction, classification, and optional evaluation as one pipeline.
- `classify.py` — Run document classification independently.
- `test_pipeline_core.py` — Validate the core local pipeline without calling the model service.

## Configuration

- `config.yaml` — Main configuration file for model settings (api_url, api_key, model, max_tokens).
- `config.yaml.example` — Configuration template file.
- `config_loader.py` — Configuration loading module with fallback defaults.

## Notes

- Model switching priority: command-line arguments > config.yaml > hardcoded defaults.
- Keep the real API URL and key in the ignored local `config.yaml`; use `config.yaml.example` as the committed template.
- Run `test_pipeline_core.py` to validate the local pipeline without network access.
