---
name: work-with-images
description: Generate, edit, compose, and understand images through external image APIs so text-only agents can complete visual tasks. Use when the user asks to create images, modify or combine one or more reference images, place a person or product into another scene, analyze ecommerce or website designs, inspect visual content, or reverse-engineer an image prompt. Trigger for Chinese requests such as 生图、改图、多图合成、图片理解、电商设计分析、网站设计分析、反推提示词.
---

# Work With Images

Use the bundled Python CLI as the deterministic tool layer. Keep image generation/editing and image understanding as separate provider capabilities.

## Locate The Tool

Run commands from the project root:

```powershell
python .agents/skills/work-with-images/scripts/image_tool.py --help
```

Read [references/providers.md](references/providers.md) when configuring credentials, changing endpoints, or adding a provider. Read [references/workflows.md](references/workflows.md) when composing multiple images or choosing an image-understanding task.

## Select A Capability

- Use `generate` for text-to-image requests.
- Use `edit` for any request that includes one or more source images, including restyling, replacement, composition, pose references, product placement, and person/scene transfer.
- Use `understand` for ecommerce design analysis, website design analysis, reverse prompting, comparison, OCR-like inspection, or general visual questions.
- Do not call `understand` automatically after generation or editing. Return the generated files when the image operation completes.

## Select The Generation Model Once

At the first generation or edit request in a conversation, fetch the live model list:

```powershell
python .agents/skills/work-with-images/scripts/image_tool.py models
```

Present the returned model IDs and ask the user to choose. Remember that choice for the current conversation and reuse it for later generation/edit requests. Fetch and ask again only when the user requests another model, the chosen model disappears, or a new conversation begins. Do not infer model capabilities from model names and do not maintain a hard-coded capability map.

## Generate Images

Require `IMAGE_GEN_API_KEY` in the environment. Preserve concrete user constraints and avoid silently adding subjects, text, logos, or stylistic details.

```powershell
python .agents/skills/work-with-images/scripts/image_tool.py generate --model MODEL_ID --prompt "PROMPT" --size 1024x1024 --n 1
```

The command downloads every returned image into `outputs/images/` by default and prints JSON containing absolute file paths. Use `--output-dir`, `--timeout`, or `--attempts` only when the request needs different values.

## Edit Or Compose Images

Pass images in meaningful order. Use an optional free-form role before `=` when the relationship matters. Roles are prompt labels, so choose names that match the task rather than a fixed schema.

```powershell
python .agents/skills/work-with-images/scripts/image_tool.py edit --model MODEL_ID --image "subject=path/to/person.png" --image "scene=path/to/location.jpg" --prompt "Place the subject from image 1 into the scene from image 2. Preserve the subject or product identity."
```

Accept project-relative paths, absolute paths, HTTP(S) URLs, data URIs, and `base64:<payload>`. Repeat `--image` for up to 16 inputs. When no role is needed, pass only the source. Do not claim pixel-perfect identity preservation; encode the user's consistency priority explicitly in the prompt.

## Understand Images

The vision provider is independent from the generation gateway. Choose `openai` or `qwen`, then provide its API key and model through environment variables. Do not attempt a vision call until those values exist.

```powershell
python .agents/skills/work-with-images/scripts/image_tool.py understand --provider openai --task ecommerce-design --image "product=path/to/design.png" --prompt "Focus on hierarchy and conversion-oriented design decisions."
```

Supported task presets are `ecommerce-design`, `web-design`, `reverse-prompt`, and `general`. Multiple images are encoded in one OpenAI-compatible Chat Completions request; actual multi-image support depends on the configured vision model. Return the analysis printed by the tool. Save it only when the user asks or when another workflow needs a file.

## Handle Failures

- Retry `429` and `5xx` responses using the tool's bounded exponential backoff. Do not retry `400`, `401`, or `403` automatically.
- Report missing environment variables without exposing credential values.
- Treat a failed download as an incomplete operation even if the provider created a remote image; include the tool error and retry only when appropriate.
- Do not switch providers or models automatically.
- Do not add automatic validation, quality scoring, or vision-based regeneration loops.
- Do not promise unsupported mask editing, inpainting, outpainting, upscaling, transparent backgrounds, or other ignored gateway parameters.
