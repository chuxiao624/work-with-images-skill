# Image Workflows

## Multi-Image Editing

Treat each input as a role in the user's composition rather than assuming the first image is always a person and the second is always a scene.

Examples:

```text
subject=person.png
scene=store-interior.jpg
```

```text
product=shoe.png
environment=running-track.jpg
style=campaign-reference.webp
```

```text
layout=wireframe.png
brand-style=reference-site.png
hero-asset=product-render.png
```

The CLI prepends explicit input-role assignments to the edit prompt. State the preservation priority in the user's terms, such as product shape, character identity, packaging text, pose, composition, lighting, or overall style. Avoid claiming that the model will preserve every attribute exactly.

## Iterative Refinement

When the user asks to adjust an image they just received, treat the previous output as the new base:

```text
current=outputs/images/edited-20250101-120000-ab12cd34-01.png
subject=path/to/person.png
```

Pass the previous output first, keep any original reference that still constrains the result, and write a prompt describing only the delta ("warm the lighting, keep everything else unchanged"). Re-running `generate` from the original text prompt produces an unrelated image and loses whatever the user already accepted.

Use `--extra seed=VALUE` when the gateway supports seeds and the user wants reproducible variations. Confirm support before promising it.

## Ecommerce Design Analysis

Use `--task ecommerce-design` to examine product and audience signals, visual hierarchy and conversion path, composition, lighting, palette, typography, promotional text, reusable art direction, and concrete improvements without inventing hidden business data.

## Website Design Analysis

Use `--task web-design` to recover page structure, grids, spacing, breakpoints, section order, typography, colors, components, imagery, interaction cues, and implementation-oriented guidance. State uncertainty where screenshots do not reveal behavior or responsive states.

## Reverse Prompting

Use `--task reverse-prompt` to produce a generation-ready prompt covering subject, scene, composition, camera, lighting, materials, color, typography, style, and constraints. Distinguish visible evidence from inferred production choices. Include concise negative constraints only when they improve reproducibility.

## General Understanding And Comparison

Use `--task general` with a direct question for description, comparison, visual QA, or text inspection. Multiple `--image` arguments are allowed, but the selected model must support multiple images in one request. If support is unknown, explain the uncertainty before calling the provider rather than silently issuing separate calls.

## Reply Language And Payload Size

Vision task prompts are written in English, but the system prompt instructs the model to answer in the language of the user's request. Pass `--language Chinese` (or any language name) when a specific output language is required regardless of the request.

Large screenshots are the most common failure cause. Local images are inlined as data URIs and share a 12 MB budget across one request; HTTP(S) images are sent as URLs and do not consume that budget. When an analysis fails on size, ask the user to downscale or crop rather than retrying the same file.
