"""Log experiment runs with full metadata."""

import json
import platform
from datetime import datetime, timezone
from pathlib import Path

EXPERIMENTS_DIR = Path(__file__).resolve().parent.parent.parent / "experiments"


def create_experiment(
    *,
    prompt_data: dict,
    result: dict,
    temperature: float,
    system_prompt: str | None = None,
) -> Path:
    """Create a timestamped experiment directory with metadata and response.

    Returns the path to the experiment directory.
    """
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d_%H-%M-%S")
    prompt_id = prompt_data["id"].replace("/", "_")
    model_name = result["model"].replace(":", "-")
    dirname = f"{ts}_{model_name}_{prompt_id}"
    exp_dir = EXPERIMENTS_DIR / dirname
    exp_dir.mkdir(parents=True, exist_ok=True)

    metadata = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "model": result["model"],
        "temperature": temperature,
        "prompt_id": prompt_data["id"],
        "prompt_domain": prompt_data["domain"],
        "prompt_title": prompt_data.get("title", ""),
        "system_prompt": system_prompt,
        "eval_count": result["eval_count"],
        "total_duration_s": result["total_duration_s"],
        "system": {
            "platform": platform.platform(),
            "python": platform.python_version(),
        },
    }
    (exp_dir / "metadata.json").write_text(json.dumps(metadata, indent=2) + "\n")

    response_md = f"# Response: {prompt_data['id']}\n\n"
    response_md += f"**Model:** {result['model']}  \n"
    response_md += f"**Temperature:** {temperature}  \n"
    response_md += f"**Duration:** {result['total_duration_s']}s  \n\n"
    response_md += "---\n\n"
    response_md += result["response"]
    (exp_dir / "response.md").write_text(response_md)

    analysis_md = f"# Analysis: {prompt_data['id']}\n\n"
    analysis_md += f"**Model:** {result['model']}  \n"
    analysis_md += f"**Date:** {ts}  \n\n"
    analysis_md += "---\n\n"
    analysis_md += "<!-- Claude's analysis goes here -->\n"
    (exp_dir / "analysis.md").write_text(analysis_md)

    return exp_dir
