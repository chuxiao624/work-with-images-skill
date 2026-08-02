# Provider Configuration

The CLI separates the generation gateway from vision providers. Store secrets only in environment variables; never write them into this skill, prompts, logs, or committed files.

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

## Vision Providers

Both reserved profiles currently use the OpenAI-compatible `POST /chat/completions` multimodal message shape. Configure only the provider being used.

| Provider | Base URL variable | Key variable | Model variable | Default base URL |
|---|---|---|---|---|
| OpenAI | `OPENAI_VISION_BASE_URL` | `OPENAI_VISION_API_KEY` | `OPENAI_VISION_MODEL` | `https://api.openai.com/v1` |
| Qwen | `QWEN_VISION_BASE_URL` | `QWEN_VISION_API_KEY` | `QWEN_VISION_MODEL` | `https://dashscope.aliyuncs.com/compatible-mode/v1` |

Shared optional variables:

| Variable | Default | Purpose |
|---|---|---|
| `IMAGE_VISION_PROVIDER` | none | Default `openai` or `qwen` profile |
| `IMAGE_VISION_TIMEOUT` | `180` | Vision request timeout in seconds |
| `IMAGE_VISION_ATTEMPTS` | `3` | Total attempts for retryable failures |

Provider APIs evolve. Before enabling a profile, confirm its base URL, model ID, accepted image content shape, multi-image support, and response schema against the actual account documentation. The current parser expects `choices[0].message.content`.

## PowerShell Session Example

```powershell
$env:IMAGE_GEN_API_KEY = "your-project-key"
$env:OPENAI_VISION_API_KEY = "your-vision-key"
$env:OPENAI_VISION_MODEL = "your-vision-model"
```

Prefer session-scoped variables or a secret manager. If a `.env` file is introduced later, ensure it is ignored by version control; the CLI intentionally does not read `.env` files itself.
