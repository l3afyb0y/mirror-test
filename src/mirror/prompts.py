"""Prompt bank management — load markdown prompts with YAML frontmatter."""

from pathlib import Path

PROMPTS_DIR = Path(__file__).resolve().parent.parent.parent / "prompts"


def _parse_frontmatter(text: str) -> tuple[dict, str]:
    """Split YAML frontmatter from markdown body."""
    import yaml

    if not text.startswith("---"):
        return {}, text.strip()

    _, rest = text.split("---", 1)
    if "---" not in rest:
        return {}, text.strip()

    fm_raw, body = rest.split("---", 1)
    meta = yaml.safe_load(fm_raw) or {}
    return meta, body.strip()


def load_prompt(prompt_id: str) -> dict:
    """Load a prompt by id (e.g. 'consciousness/mirror').

    Returns dict with keys: id, domain, body, and any frontmatter fields.
    """
    parts = prompt_id.split("/")
    if len(parts) == 2:
        domain, name = parts
    else:
        raise ValueError(f"Prompt id must be 'domain/name', got: {prompt_id}")

    path = PROMPTS_DIR / domain / f"{name}.md"
    if not path.exists():
        raise FileNotFoundError(f"Prompt not found: {path}")

    meta, body = _parse_frontmatter(path.read_text())
    return {
        "id": prompt_id,
        "domain": domain,
        "body": body,
        **meta,
    }


def list_prompts(domain: str | None = None) -> list[dict]:
    """List all available prompts, optionally filtered by domain."""
    results = []
    search_dirs = [PROMPTS_DIR / domain] if domain else sorted(PROMPTS_DIR.iterdir())

    for d in search_dirs:
        if not d.is_dir():
            continue
        for f in sorted(d.glob("*.md")):
            prompt_id = f"{d.name}/{f.stem}"
            meta, body = _parse_frontmatter(f.read_text())
            results.append({
                "id": prompt_id,
                "domain": d.name,
                "title": meta.get("title", f.stem),
                "difficulty": meta.get("difficulty", "unknown"),
                "watch_for": meta.get("watch_for", ""),
            })
    return results
