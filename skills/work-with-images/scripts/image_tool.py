#!/usr/bin/env python3
"""Project-local image generation, editing, and understanding CLI."""

from __future__ import annotations

import argparse
import base64
import binascii
import json
import mimetypes
import os
import re
import sys
import time
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable
from urllib import error, parse, request


DEFAULT_GEN_BASE_URL = "https://wisart.kuaileshifu.com/v1"
DEFAULT_OUTPUT_DIR = "outputs/images"
DEFAULT_TIMEOUT = 180.0
DEFAULT_ATTEMPTS = 3
RETRYABLE_STATUS = {429, 500, 502, 503, 504}
SUPPORTED_IMAGE_TYPES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/gif": ".gif",
}
ROLE_PATTERN = re.compile(r"^[^\W\d_][\w -]{0,63}$", re.UNICODE)

VISION_PROFILES = {
    "openai": {
        "base_url_env": "OPENAI_VISION_BASE_URL",
        "base_url": "https://api.openai.com/v1",
        "api_key_env": "OPENAI_VISION_API_KEY",
        "model_env": "OPENAI_VISION_MODEL",
    },
    "qwen": {
        "base_url_env": "QWEN_VISION_BASE_URL",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "api_key_env": "QWEN_VISION_API_KEY",
        "model_env": "QWEN_VISION_MODEL",
    },
}

TASK_PROMPTS = {
    "general": (
        "Answer the user's visual question from the supplied image evidence. "
        "Separate visible facts from uncertain inferences and compare images by their assigned roles when relevant."
    ),
    "ecommerce-design": (
        "Analyze the supplied ecommerce design as a senior visual and conversion designer. Cover the product and "
        "audience signals, hierarchy, composition, lighting, palette, typography, promotional text, conversion path, "
        "reusable art direction, and concrete improvements. Do not invent business metrics or unseen details."
    ),
    "web-design": (
        "Analyze the supplied website design as a senior product designer. Recover the visible information architecture, "
        "section order, grid, spacing, typography, colors, components, imagery, and interaction or responsive cues. "
        "Give implementation-oriented guidance and label behavior that cannot be determined from the image."
    ),
    "reverse-prompt": (
        "Reverse-engineer the supplied image into a generation-ready prompt. Describe subject, scene, composition, "
        "camera, lighting, materials, color, typography, style, and important constraints. Distinguish visible evidence "
        "from inferred production choices and add concise negative constraints only when useful."
    ),
}


class ToolError(RuntimeError):
    pass


@dataclass
class ImageInput:
    data: bytes
    mime_type: str
    filename: str
    role: str | None = None


def env_float(name: str, default: float) -> float:
    value = os.environ.get(name)
    if value is None:
        return default
    try:
        parsed = float(value)
    except ValueError as exc:
        raise ToolError(f"{name} must be a number") from exc
    if parsed <= 0:
        raise ToolError(f"{name} must be greater than zero")
    return parsed


def env_int(name: str, default: int) -> int:
    value = os.environ.get(name)
    if value is None:
        return default
    try:
        parsed = int(value)
    except ValueError as exc:
        raise ToolError(f"{name} must be an integer") from exc
    if parsed < 1:
        raise ToolError(f"{name} must be at least 1")
    return parsed


def require_env(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise ToolError(f"Missing required environment variable: {name}")
    return value


def api_url(base_url: str, path: str) -> str:
    return f"{base_url.rstrip('/')}/{path.lstrip('/')}"


def decode_error_body(body: bytes) -> str:
    text = body.decode("utf-8", errors="replace").strip()
    if not text:
        return "empty response body"
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return text[:500]
    if isinstance(payload, dict):
        detail = payload.get("error") or payload.get("message") or payload.get("detail")
        if isinstance(detail, dict):
            detail = detail.get("message") or detail
        if detail:
            return str(detail)[:500]
    return text[:500]


def http_request(
    method: str,
    url: str,
    *,
    headers: dict[str, str] | None = None,
    body: bytes | None = None,
    timeout: float,
    attempts: int,
) -> tuple[bytes, str | None]:
    final_error: Exception | None = None
    for attempt in range(1, attempts + 1):
        req = request.Request(url, data=body, headers=headers or {}, method=method)
        try:
            with request.urlopen(req, timeout=timeout) as response:
                return response.read(), response.headers.get("Content-Type")
        except error.HTTPError as exc:
            response_body = exc.read()
            message = decode_error_body(response_body)
            final_error = ToolError(f"HTTP {exc.code} from {url}: {message}")
            if exc.code not in RETRYABLE_STATUS or attempt == attempts:
                raise final_error from exc
        except (error.URLError, TimeoutError, OSError) as exc:
            final_error = ToolError(f"Request failed for {url}: {exc}")
            if attempt == attempts:
                raise final_error from exc
        time.sleep(min(2 ** (attempt - 1), 8))
    raise ToolError(str(final_error or "Request failed"))


def json_request(
    method: str,
    url: str,
    *,
    api_key: str,
    payload: dict[str, Any] | None,
    timeout: float,
    attempts: int,
) -> dict[str, Any]:
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Accept": "application/json",
        "User-Agent": "work-with-images/1.0",
    }
    body = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    raw, _ = http_request(method, url, headers=headers, body=body, timeout=timeout, attempts=attempts)
    try:
        result = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ToolError(f"Provider returned invalid JSON from {url}") from exc
    if not isinstance(result, dict):
        raise ToolError(f"Provider returned an unexpected JSON value from {url}")
    return result


def detect_mime(data: bytes, name: str = "") -> str:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    guessed, _ = mimetypes.guess_type(name)
    if guessed in SUPPORTED_IMAGE_TYPES:
        return guessed
    raise ToolError(f"Unsupported or unrecognized image format: {name or 'image data'}")


def safe_filename(name: str, mime_type: str) -> str:
    base = Path(name).name or "image"
    base = re.sub(r"[^A-Za-z0-9._-]", "_", base)
    suffix = Path(base).suffix.lower()
    expected = SUPPORTED_IMAGE_TYPES[mime_type]
    if suffix not in {".jpg", ".jpeg", ".png", ".webp", ".gif"}:
        base = f"{base}{expected}"
    return base


def split_role_source(spec: str) -> tuple[str | None, str]:
    if "=" in spec:
        possible_role, source = spec.split("=", 1)
        if ROLE_PATTERN.fullmatch(possible_role) and source:
            return possible_role, source
    return None, spec


def parse_data_uri(source: str) -> tuple[bytes, str]:
    header, separator, encoded = source.partition(",")
    if not separator:
        raise ToolError("Invalid data URI")
    metadata = header[5:]
    mime_type = metadata.split(";", 1)[0] or "image/png"
    try:
        if ";base64" in metadata:
            data = base64.b64decode(encoded, validate=True)
        else:
            data = parse.unquote_to_bytes(encoded)
    except (binascii.Error, ValueError) as exc:
        raise ToolError("Invalid image data URI") from exc
    return data, mime_type


def load_image(spec: str, *, timeout: float, attempts: int) -> ImageInput:
    role, source = split_role_source(spec)
    if source.startswith("data:"):
        data, declared_mime = parse_data_uri(source)
        mime_type = detect_mime(data)
        if declared_mime not in SUPPORTED_IMAGE_TYPES or declared_mime != mime_type:
            declared_mime = mime_type
        return ImageInput(data, declared_mime, safe_filename("image", declared_mime), role)
    if source.startswith("base64:"):
        try:
            data = base64.b64decode(source[7:], validate=True)
        except binascii.Error as exc:
            raise ToolError("Invalid base64 image payload") from exc
        mime_type = detect_mime(data)
        return ImageInput(data, mime_type, safe_filename("image", mime_type), role)
    if source.startswith(("http://", "https://")):
        data, content_type = http_request(
            "GET",
            source,
            headers={"User-Agent": "work-with-images/1.0"},
            timeout=timeout,
            attempts=attempts,
        )
        url_name = Path(parse.urlparse(source).path).name or "image"
        mime_type = (content_type or "").split(";", 1)[0].strip().lower()
        if mime_type not in SUPPORTED_IMAGE_TYPES:
            mime_type = detect_mime(data, url_name)
        return ImageInput(data, mime_type, safe_filename(url_name, mime_type), role)
    path = Path(source).expanduser()
    if not path.is_file():
        raise ToolError(f"Image file does not exist: {path}")
    data = path.read_bytes()
    mime_type = detect_mime(data, path.name)
    return ImageInput(data, mime_type, safe_filename(path.name, mime_type), role)


def encode_multipart(fields: Iterable[tuple[str, str]], images: list[ImageInput]) -> tuple[bytes, str]:
    boundary = f"----work-with-images-{uuid.uuid4().hex}"
    chunks: list[bytes] = []

    def add_line(value: str = "") -> None:
        chunks.append(value.encode("utf-8") + b"\r\n")

    for name, value in fields:
        add_line(f"--{boundary}")
        add_line(f'Content-Disposition: form-data; name="{name}"')
        add_line()
        add_line(value)
    for image in images:
        add_line(f"--{boundary}")
        add_line(f'Content-Disposition: form-data; name="image"; filename="{image.filename}"')
        add_line(f"Content-Type: {image.mime_type}")
        add_line()
        chunks.append(image.data + b"\r\n")
    add_line(f"--{boundary}--")
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


def generation_config(args: argparse.Namespace) -> tuple[str, str, float, int]:
    base_url = args.base_url or os.environ.get("IMAGE_GEN_BASE_URL", DEFAULT_GEN_BASE_URL)
    api_key = require_env("IMAGE_GEN_API_KEY")
    timeout = args.timeout if args.timeout is not None else env_float("IMAGE_GEN_TIMEOUT", DEFAULT_TIMEOUT)
    attempts = args.attempts if args.attempts is not None else env_int("IMAGE_GEN_ATTEMPTS", DEFAULT_ATTEMPTS)
    return base_url, api_key, timeout, attempts


def vision_config(args: argparse.Namespace) -> tuple[str, str, str, float, int, str]:
    provider = args.provider or os.environ.get("IMAGE_VISION_PROVIDER")
    if provider not in VISION_PROFILES:
        raise ToolError("Choose a vision provider with --provider openai|qwen or IMAGE_VISION_PROVIDER")
    profile = VISION_PROFILES[provider]
    base_url = args.base_url or os.environ.get(profile["base_url_env"], profile["base_url"])
    api_key = require_env(profile["api_key_env"])
    model = args.model or os.environ.get(profile["model_env"])
    if not model:
        raise ToolError(f"Pass --model or set {profile['model_env']}")
    timeout = args.timeout if args.timeout is not None else env_float("IMAGE_VISION_TIMEOUT", DEFAULT_TIMEOUT)
    attempts = args.attempts if args.attempts is not None else env_int("IMAGE_VISION_ATTEMPTS", DEFAULT_ATTEMPTS)
    return base_url, api_key, model, timeout, attempts, provider


def output_directory(args: argparse.Namespace) -> Path:
    directory = Path(args.output_dir or os.environ.get("IMAGE_OUTPUT_DIR", DEFAULT_OUTPUT_DIR)).expanduser()
    directory.mkdir(parents=True, exist_ok=True)
    return directory.resolve()


def decode_b64_image(value: str) -> bytes:
    if value.startswith("data:"):
        data, _ = parse_data_uri(value)
        return data
    try:
        return base64.b64decode(value, validate=True)
    except binascii.Error as exc:
        raise ToolError("Provider returned invalid b64_json image data") from exc


def write_unique_image(directory: Path, data: bytes, *, prefix: str, index: int, name_hint: str = "") -> Path:
    mime_type = detect_mime(data, name_hint)
    extension = SUPPORTED_IMAGE_TYPES[mime_type]
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    filename = f"{prefix}-{timestamp}-{uuid.uuid4().hex[:8]}-{index:02d}{extension}"
    destination = directory / filename
    destination.write_bytes(data)
    return destination.resolve()


def save_image_response(
    response: dict[str, Any],
    *,
    directory: Path,
    prefix: str,
    timeout: float,
    attempts: int,
) -> tuple[list[str], list[str]]:
    items = response.get("data")
    if not isinstance(items, list) or not items:
        raise ToolError("Provider response does not contain image data")
    files: list[str] = []
    remote_urls: list[str] = []
    for index, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            raise ToolError("Provider returned a malformed image item")
        url = item.get("url")
        b64_json = item.get("b64_json")
        if isinstance(url, str) and url:
            remote_urls.append(url)
            data, content_type = http_request(
                "GET",
                url,
                headers={"User-Agent": "work-with-images/1.0"},
                timeout=timeout,
                attempts=attempts,
            )
            hint = parse.urlparse(url).path
            if content_type:
                hint = f"image{SUPPORTED_IMAGE_TYPES.get(content_type.split(';', 1)[0].lower(), '')}"
        elif isinstance(b64_json, str) and b64_json:
            data = decode_b64_image(b64_json)
            hint = ""
        else:
            raise ToolError("Image item contains neither url nor b64_json")
        files.append(str(write_unique_image(directory, data, prefix=prefix, index=index, name_hint=hint)))
    return files, remote_urls


def command_models(args: argparse.Namespace) -> dict[str, Any]:
    if args.provider == "generation":
        base_url, api_key, timeout, attempts = generation_config(args)
    else:
        profile = VISION_PROFILES[args.provider]
        base_url = args.base_url or os.environ.get(profile["base_url_env"], profile["base_url"])
        api_key = require_env(profile["api_key_env"])
        timeout = args.timeout if args.timeout is not None else env_float("IMAGE_VISION_TIMEOUT", DEFAULT_TIMEOUT)
        attempts = args.attempts if args.attempts is not None else env_int("IMAGE_VISION_ATTEMPTS", DEFAULT_ATTEMPTS)
    response = json_request(
        "GET", api_url(base_url, "models"), api_key=api_key, payload=None, timeout=timeout, attempts=attempts
    )
    data = response.get("data")
    models = [item.get("id") for item in data or [] if isinstance(item, dict) and item.get("id")]
    return {"provider": args.provider, "models": models}


def command_generate(args: argparse.Namespace) -> dict[str, Any]:
    base_url, api_key, timeout, attempts = generation_config(args)
    payload: dict[str, Any] = {
        "model": args.model,
        "prompt": args.prompt,
        "n": args.n,
        "response_format": args.response_format,
    }
    if args.size:
        payload["size"] = args.size
    if args.quality:
        payload["quality"] = args.quality
    response = json_request(
        "POST",
        api_url(base_url, "images/generations"),
        api_key=api_key,
        payload=payload,
        timeout=timeout,
        attempts=attempts,
    )
    files, remote_urls = save_image_response(
        response, directory=output_directory(args), prefix="generated", timeout=timeout, attempts=attempts
    )
    return {"action": "generate", "model": args.model, "files": files, "remote_urls": remote_urls}


def role_instructions(images: list[ImageInput]) -> str:
    if not any(image.role for image in images):
        return ""
    lines = ["Input image roles (follow these assignments exactly):"]
    lines.extend(
        f"- Image {index}: {image.role or f'reference-{index}'}"
        for index, image in enumerate(images, start=1)
    )
    return "\n".join(lines) + "\n\n"


def command_edit(args: argparse.Namespace) -> dict[str, Any]:
    base_url, api_key, timeout, attempts = generation_config(args)
    if len(args.image) > 16:
        raise ToolError("The generation gateway accepts at most 16 images")
    images = [load_image(spec, timeout=timeout, attempts=attempts) for spec in args.image]
    prompt = role_instructions(images) + args.prompt
    fields = [
        ("model", args.model),
        ("prompt", prompt),
        ("n", str(args.n)),
        ("response_format", args.response_format),
    ]
    if args.size:
        fields.append(("size", args.size))
    body, content_type = encode_multipart(fields, images)
    raw, _ = http_request(
        "POST",
        api_url(base_url, "images/edits"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Accept": "application/json",
            "Content-Type": content_type,
            "User-Agent": "work-with-images/1.0",
        },
        body=body,
        timeout=timeout,
        attempts=attempts,
    )
    try:
        response = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ToolError("Provider returned invalid JSON from the edit endpoint") from exc
    if not isinstance(response, dict):
        raise ToolError("Provider returned an unexpected JSON value from the edit endpoint")
    files, remote_urls = save_image_response(
        response, directory=output_directory(args), prefix="edited", timeout=timeout, attempts=attempts
    )
    return {
        "action": "edit",
        "model": args.model,
        "input_count": len(images),
        "roles": [image.role for image in images],
        "files": files,
        "remote_urls": remote_urls,
    }


def image_to_data_uri(image: ImageInput) -> str:
    encoded = base64.b64encode(image.data).decode("ascii")
    return f"data:{image.mime_type};base64,{encoded}"


def parse_message_content(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                text = item.get("text")
                if isinstance(text, str):
                    parts.append(text)
        if parts:
            return "\n".join(parts)
    raise ToolError("Vision provider returned an unsupported message content shape")


def command_understand(args: argparse.Namespace) -> dict[str, Any]:
    base_url, api_key, model, timeout, attempts, provider = vision_config(args)
    images = [load_image(spec, timeout=timeout, attempts=attempts) for spec in args.image]
    question = TASK_PROMPTS[args.task]
    if args.prompt:
        question = f"{question}\n\nUser request:\n{args.prompt}"
    assignments = role_instructions(images).strip()
    if assignments:
        question = f"{assignments}\n\n{question}"
    content: list[dict[str, Any]] = [{"type": "text", "text": question}]
    content.extend(
        {"type": "image_url", "image_url": {"url": image_to_data_uri(image)}} for image in images
    )
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": "Be precise, evidence-based, and useful to a professional designer."},
            {"role": "user", "content": content},
        ],
    }
    response = json_request(
        "POST",
        api_url(base_url, "chat/completions"),
        api_key=api_key,
        payload=payload,
        timeout=timeout,
        attempts=attempts,
    )
    try:
        analysis = parse_message_content(response["choices"][0]["message"]["content"])
    except (KeyError, IndexError, TypeError) as exc:
        raise ToolError("Vision provider response is missing choices[0].message.content") from exc
    saved_to = None
    if args.output:
        output_path = Path(args.output).expanduser().resolve()
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(analysis, encoding="utf-8")
        saved_to = str(output_path)
    return {
        "action": "understand",
        "provider": provider,
        "model": model,
        "task": args.task,
        "input_count": len(images),
        "analysis": analysis,
        "saved_to": saved_to,
    }


def add_network_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--base-url", help="Override the configured provider base URL")
    parser.add_argument("--timeout", type=float, help="Request timeout in seconds")
    parser.add_argument("--attempts", type=int, help="Total attempts for retryable failures")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    models = subparsers.add_parser("models", help="List models exposed by a provider")
    models.add_argument("--provider", choices=["generation", "openai", "qwen"], default="generation")
    add_network_options(models)
    models.set_defaults(handler=command_models)

    generate = subparsers.add_parser("generate", help="Generate and download images")
    generate.add_argument("--model", required=True)
    generate.add_argument("--prompt", required=True)
    generate.add_argument("--size")
    generate.add_argument("--quality", choices=["auto", "low", "medium", "high", "hd"])
    generate.add_argument("--n", type=int, choices=range(1, 6), default=1, metavar="1..5")
    generate.add_argument("--response-format", choices=["url", "b64_json"], default="url")
    generate.add_argument("--output-dir")
    add_network_options(generate)
    generate.set_defaults(handler=command_generate)

    edit = subparsers.add_parser("edit", help="Edit or compose one or more images")
    edit.add_argument("--model", required=True)
    edit.add_argument("--prompt", required=True)
    edit.add_argument("--image", action="append", required=True, help="[role=]path|URL|data URI|base64:payload")
    edit.add_argument("--size")
    edit.add_argument("--n", type=int, choices=range(1, 6), default=1, metavar="1..5")
    edit.add_argument("--response-format", choices=["url", "b64_json"], default="url")
    edit.add_argument("--output-dir")
    add_network_options(edit)
    edit.set_defaults(handler=command_edit)

    understand = subparsers.add_parser("understand", help="Analyze one or more images with a vision model")
    understand.add_argument("--provider", choices=["openai", "qwen"])
    understand.add_argument("--model")
    understand.add_argument("--task", choices=sorted(TASK_PROMPTS), default="general")
    understand.add_argument("--image", action="append", required=True, help="[role=]path|URL|data URI|base64:payload")
    understand.add_argument("--prompt")
    understand.add_argument("--output", help="Optional UTF-8 text output path")
    add_network_options(understand)
    understand.set_defaults(handler=command_understand)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.timeout is not None and args.timeout <= 0:
        parser.error("--timeout must be greater than zero")
    if args.attempts is not None and args.attempts < 1:
        parser.error("--attempts must be at least 1")
    try:
        result = args.handler(args)
    except ToolError as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
