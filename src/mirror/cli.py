"""CLI for mirror-test experiment framework."""

import click


@click.group()
def cli():
    """mirror-test: AI philosophy experiment framework."""


@cli.command()
@click.argument("model")
def pull(model):
    """Pull a model via Ollama."""
    from mirror.runner import pull_model

    click.echo(f"Pulling {model}...")
    pull_model(model)
    click.echo(f"Done. {model} is ready.")


@cli.command("list-models")
def list_models():
    """Show models available in Ollama."""
    from mirror.runner import list_models as _list_models

    try:
        models = _list_models()
    except Exception:
        click.echo("Error: Cannot connect to Ollama at localhost:11434. Is it running?")
        raise SystemExit(1)
    if not models:
        click.echo("No models found. Use 'mirror pull <model>' to download one.")
        return
    for m in models:
        size_gb = m.get("size", 0) / 1e9
        click.echo(f"  {m['name']:<30} {size_gb:.1f}GB")


@cli.command("list-prompts")
@click.argument("domain", required=False)
def list_prompts(domain):
    """Show available prompts, optionally filtered by domain."""
    from mirror.prompts import list_prompts as _list_prompts

    prompts = _list_prompts(domain)
    if not prompts:
        click.echo("No prompts found.")
        return

    current_domain = None
    for p in prompts:
        if p["domain"] != current_domain:
            current_domain = p["domain"]
            click.echo(f"\n[{current_domain}]")
        click.echo(f"  {p['id']:<35} {p.get('difficulty', ''):<10} {p.get('title', '')}")


@cli.command()
@click.argument("prompt_id")
@click.option("--model", "-m", default="deepseek-r1:7b", help="Ollama model name")
@click.option("--temp", "-t", default=0.7, type=float, help="Temperature")
@click.option("--system", "-s", default=None, help="System prompt override")
def run(prompt_id, model, temp, system):
    """Run a single experiment."""
    from mirror.logger import create_experiment
    from mirror.prompts import load_prompt
    from mirror.runner import generate

    prompt_data = load_prompt(prompt_id)

    click.echo(f"Prompt: {prompt_data['id']}")
    click.echo(f"Model:  {model}")
    click.echo(f"Temp:   {temp}")
    if prompt_data.get("watch_for"):
        click.echo(f"Watch:  {prompt_data['watch_for']}")
    click.echo("─" * 60)

    result = generate(model, prompt_data["body"], temperature=temp, system=system)

    click.echo("─" * 60)
    click.echo(f"Tokens: {result['eval_count']}  Duration: {result['total_duration_s']}s")

    exp_dir = create_experiment(
        prompt_data=prompt_data,
        result=result,
        temperature=temp,
        system_prompt=system,
    )
    click.echo(f"Logged: {exp_dir}")


@cli.command("run-suite")
@click.argument("domain")
@click.option("--model", "-m", default="deepseek-r1:7b", help="Ollama model name")
@click.option("--temp", "-t", default=0.7, type=float, help="Temperature")
def run_suite(domain, model, temp):
    """Run all prompts in a domain."""
    from mirror.logger import create_experiment
    from mirror.prompts import list_prompts as _list_prompts, load_prompt
    from mirror.runner import generate

    prompts = _list_prompts(domain)
    if not prompts:
        click.echo(f"No prompts found in domain '{domain}'.")
        return

    click.echo(f"Running {len(prompts)} prompts from [{domain}] on {model}")
    click.echo("=" * 60)

    for i, p in enumerate(prompts, 1):
        prompt_data = load_prompt(p["id"])
        click.echo(f"\n[{i}/{len(prompts)}] {p['id']}")
        click.echo("─" * 60)

        result = generate(model, prompt_data["body"], temperature=temp)

        click.echo("─" * 60)

        exp_dir = create_experiment(
            prompt_data=prompt_data,
            result=result,
            temperature=temp,
        )
        click.echo(f"Logged: {exp_dir}")


@cli.command()
@click.argument("experiment_dir")
def analyze(experiment_dir):
    """Show experiment details for analysis annotation."""
    from pathlib import Path

    from mirror.analysis import load_experiment

    exp = load_experiment(Path(experiment_dir))

    click.echo(f"Prompt:  {exp['metadata']['prompt_id']}")
    click.echo(f"Model:   {exp['metadata']['model']}")
    click.echo(f"Temp:    {exp['metadata']['temperature']}")
    click.echo(f"Tokens:  {exp['metadata']['eval_count']}")
    click.echo("─" * 60)
    click.echo(exp["response"])
    click.echo("─" * 60)
    click.echo(f"Analysis file: {Path(experiment_dir) / 'analysis.md'}")


@cli.command()
@click.argument("exp1")
@click.argument("exp2")
def compare(exp1, exp2):
    """Side-by-side comparison of two experiments."""
    from pathlib import Path

    from mirror.analysis import compare_experiments

    data = compare_experiments(Path(exp1), Path(exp2))

    for label, exp in [("A", data["a"]), ("B", data["b"])]:
        click.echo(f"\n{'=' * 30} [{label}] {'=' * 30}")
        click.echo(f"Model:  {exp['metadata']['model']}")
        click.echo(f"Prompt: {exp['metadata']['prompt_id']}")
        click.echo(f"Temp:   {exp['metadata']['temperature']}")
        click.echo("─" * 60)
        click.echo(exp["response"])


@cli.command()
@click.option("--domain", "-d", default=None, help="Filter by domain")
def report(domain):
    """List all experiments."""
    from mirror.analysis import list_experiments

    experiments = list_experiments(domain)
    if not experiments:
        click.echo("No experiments found.")
        return

    click.echo(f"{'Timestamp':<22} {'Model':<25} {'Prompt':<30} {'Duration':>8}")
    click.echo("─" * 90)
    for e in experiments:
        ts = e["timestamp"][:19].replace("T", " ")
        click.echo(f"{ts:<22} {e['model']:<25} {e['prompt_id']:<30} {e['duration_s']:>7.1f}s")
