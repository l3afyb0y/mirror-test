"""Send prompts to Ollama API and capture responses."""

import time

import httpx

OLLAMA_BASE = "http://localhost:11434"


def list_models() -> list[dict]:
    """List models available in Ollama."""
    resp = httpx.get(f"{OLLAMA_BASE}/api/tags", timeout=10)
    resp.raise_for_status()
    return resp.json().get("models", [])


def pull_model(name: str) -> None:
    """Pull a model via Ollama, streaming progress to stdout."""
    with httpx.stream(
        "POST",
        f"{OLLAMA_BASE}/api/pull",
        json={"name": name},
        timeout=None,
    ) as resp:
        resp.raise_for_status()
        for line in resp.iter_lines():
            if line:
                import json

                data = json.loads(line)
                status = data.get("status", "")
                if "completed" in data and "total" in data:
                    pct = int(data["completed"] / data["total"] * 100)
                    print(f"\r{status}: {pct}%", end="", flush=True)
                else:
                    print(f"\r{status}", end="", flush=True)
    print()


def generate(
    model: str,
    prompt: str,
    *,
    system: str | None = None,
    temperature: float = 0.7,
    stream_to_stdout: bool = True,
) -> dict:
    """Run a prompt against an Ollama model.

    Returns dict with keys: response, total_duration_s, eval_count, model.
    """
    payload: dict = {
        "model": model,
        "prompt": prompt,
        "stream": True,
        "options": {"temperature": temperature},
    }
    if system:
        payload["system"] = system

    chunks: list[str] = []
    eval_count = 0
    total_duration_ns = 0
    t0 = time.monotonic()

    with httpx.stream(
        "POST",
        f"{OLLAMA_BASE}/api/generate",
        json=payload,
        timeout=None,
    ) as resp:
        resp.raise_for_status()
        for line in resp.iter_lines():
            if not line:
                continue
            import json

            data = json.loads(line)
            token = data.get("response", "")
            if token and stream_to_stdout:
                print(token, end="", flush=True)
            chunks.append(token)

            if data.get("done"):
                eval_count = data.get("eval_count", 0)
                total_duration_ns = data.get("total_duration", 0)

    if stream_to_stdout:
        print()

    elapsed = time.monotonic() - t0
    return {
        "response": "".join(chunks),
        "total_duration_s": round(total_duration_ns / 1e9, 2) if total_duration_ns else round(elapsed, 2),
        "eval_count": eval_count,
        "model": model,
    }
