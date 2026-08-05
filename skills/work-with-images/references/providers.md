# Provider Configuration

The CLI separates the generation gateway from the vision endpoint. Store secrets only in environment variables; never write them into this skill, prompts, logs, or committed files.

Run `python SKILL_DIR/scripts/image_tool.py doctor` at any time to see which variables are in effect. It prints `set` or `missing` for credentials and never prints a secret value.

## Generation And Editing

| Variable | Required | Default | Purpose |
|---|---:|---|---|
| `IMAGE_GEN_API_KEY` | yes | none | Bearer token for models, generation, and editing |
| `IMAGE_GEN_BASE_URL` | no | `https://wisart.kuaileshifu.com/v1` | OpenAI-compatible image gateway |
| `IMAGE_GEN_TIMEOUT` | no | `180` | Request timeout in seconds |
| `IMAGE_GEN_ATTEMPTS` | no | `3` | Total attempts for retryable failures |
| `IMAGE_OUTPUT_DIR` | no | `outputs/images` | Default local image directory |

The gateway is expected to expose `GET /models`, `POST /images/generations` with JSON, and `POST /images/edits` with multipart form data and repeated `image` fields.

Always request `response_format=url` unless a caller explicitly needs Base64. The CLI accepts either `url` or `b64_json` in the response and downloads or decodes it locally.

`IMAGE_OUTPUT_DIR` defaults to a path relative to the current working directory, so run the CLI from the project root. `doctor` reports both the configured and the resolved absolute directory.

## Vision

Every supported vision endpoint speaks the same OpenAI-compatible `POST /chat/completions` multimodal shape, so one generic variable set covers all of them:

| Variable | Required | Purpose |
|---|---:|---|
| `IMAGE_VISION_BASE_URL` | conditional | Endpoint base URL; optional when `--provider` supplies a preset |
| `IMAGE_VISION_API_KEY` | yes | Bearer token for the vision endpoint |
| `IMAGE_VISION_MODEL` | yes | Vision model ID; `--model` overrides it |
| `IMAGE_VISION_PROVIDER` | no | Default preset used when `--provider` is omitted |
| `IMAGE_VISION_TIMEOUT` | no | Request timeout in seconds, default `180` |
| `IMAGE_VISION_ATTEMPTS` | no | Total attempts for retryable failures, default `3` |

`--provider` selects a preset that only supplies a default base URL:

| Preset | Default base URL |
|---|---|
| `openai` | `https://api.openai.com/v1` |
| `qwen` | `https://dashscope.aliyuncs.com/compatible-mode/v1` |
| `gateway` | Reuses `IMAGE_GEN_BASE_URL` and `IMAGE_GEN_API_KEY` |

Use `gateway` when the image gateway also serves vision models. That path needs no extra credentials — only `IMAGE_VISION_MODEL`. For any other endpoint, set `IMAGE_VISION_BASE_URL` explicitly and omit `--provider`.

Resolution order for each value is: command-line flag, then the generic `IMAGE_VISION_*` variable, then the preset's legacy variable, then the preset default. The legacy names `OPENAI_VISION_BASE_URL` / `OPENAI_VISION_API_KEY` / `OPENAI_VISION_MODEL` and their `QWEN_VISION_*` counterparts still work for existing setups; prefer the generic names for new ones.

Provider APIs evolve. Before enabling an endpoint, confirm its base URL, model ID, accepted image content shape, multi-image support, and response schema against the actual account documentation. The current parser expects `choices[0].message.content`.

## Request Limits

The CLI rejects oversized payloads locally instead of letting the provider return an opaque error:

| Limit | Value | Applies to |
|---|---:|---|
| Per input image | 20 MB | every `--image` source |
| Combined upload | 64 MB | `edit` multipart body |
| Combined inline payload | 12 MB | `understand` images encoded as data URIs |

`understand` passes HTTP(S) sources to the provider as URLs, so remote images do not count toward the inline budget unless `--inline-remote` is set.

## PowerShell Session Example

```powershell
$env:IMAGE_GEN_API_KEY = "your-project-key"

# Option A: reuse the gateway for vision
$env:IMAGE_VISION_PROVIDER = "gateway"
$env:IMAGE_VISION_MODEL = "your-vision-model"

# Option B: a separate vision endpoint
$env:IMAGE_VISION_BASE_URL = "https://api.openai.com/v1"
$env:IMAGE_VISION_API_KEY = "your-vision-key"
$env:IMAGE_VISION_MODEL = "your-vision-model"
```

Prefer session-scoped variables or a secret manager. If a `.env` file is introduced later, ensure it is ignored by version control; the CLI intentionally does not read `.env` files itself.
