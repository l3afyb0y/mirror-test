"""Analysis and annotation helpers for experiment results."""

import json
from pathlib import Path


def load_experiment(exp_path: Path) -> dict:
    """Load an experiment's metadata and response."""
    meta_path = exp_path / "metadata.json"
    response_path = exp_path / "response.md"
    analysis_path = exp_path / "analysis.md"

    if not meta_path.exists():
        raise FileNotFoundError(f"No metadata.json in {exp_path}")

    metadata = json.loads(meta_path.read_text())
    response = response_path.read_text() if response_path.exists() else ""
    analysis = analysis_path.read_text() if analysis_path.exists() else ""

    return {
        "path": str(exp_path),
        "metadata": metadata,
        "response": response,
        "analysis": analysis,
    }


def compare_experiments(path_a: Path, path_b: Path) -> dict:
    """Load two experiments for side-by-side comparison."""
    return {
        "a": load_experiment(path_a),
        "b": load_experiment(path_b),
    }


def list_experiments(domain: str | None = None) -> list[dict]:
    """List all logged experiments, optionally filtered by domain."""
    from mirror.logger import EXPERIMENTS_DIR

    results = []
    if not EXPERIMENTS_DIR.exists():
        return results

    for exp_dir in sorted(EXPERIMENTS_DIR.iterdir(), reverse=True):
        if not exp_dir.is_dir():
            continue
        meta_path = exp_dir / "metadata.json"
        if not meta_path.exists():
            continue
        metadata = json.loads(meta_path.read_text())
        if domain and metadata.get("prompt_domain") != domain:
            continue
        results.append({
            "dir": exp_dir.name,
            "model": metadata.get("model", "?"),
            "prompt_id": metadata.get("prompt_id", "?"),
            "timestamp": metadata.get("timestamp", "?"),
            "duration_s": metadata.get("total_duration_s", 0),
        })
    return results
