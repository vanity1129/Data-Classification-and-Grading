# Data Security Repository

## Scripts

- `test_secllm_image.py` — Test image detection model. Sends an image to `Secllm-image-Detection` via `/v1/chat/completions` with a prompt. Supports `--image`, `--api-url`, `--api-key`, `--model`, `--prompt`, `--max-tokens`, `--output`.
- `test_secllm_v35_lite.py` — Simple interactive test for `secllm-v3.5-lite` text chat. Reads prompt from stdin and prints the response.
- `test_model_switch.py` — Test model switching functionality. Validates config file loading, command-line argument parsing, and config priority (CLI > config file > defaults).

## Configuration

- `config.yaml` — Main configuration file for model settings (api_url, api_key, model, max_tokens).
- `config.yaml.example` — Configuration template file.
- `config_loader.py` — Configuration loading module with fallback defaults.

## Notes

- Both scripts use a localhost placeholder by default. Override the API URL and key via command-line arguments or local configuration.
- On Windows, stdout is reconfigured to UTF-8 to avoid GBK encoding issues with emoji output.
- Image test uses base64 encoding of the image file embedded in a multi-modal message payload.
- Model switching priority: command-line arguments > config.yaml > hardcoded defaults.
- Run `test_model_switch.py` to validate model switching functionality.
