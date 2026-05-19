from __future__ import annotations

import argparse
import asyncio
import json
import os
from pathlib import Path

from dotenv import load_dotenv

from src.pipeline import run_study_pipeline, run_single_pipeline

DEFAULT_CONFIG = {
    "model": "openai/gpt-4o-mini",
    "temperature": 0.8,
    "max_retries": 3,
    "concurrency": 10,
    "count": 50,
    "base_url": "https://openrouter.ai/api/v1",
    "output_dir": "output",
    "study": "data/study.json",
    "demographics": "data/demographics.json",
}


def load_config(config_path: str | None) -> dict:
    if config_path and Path(config_path).exists():
        with open(config_path) as f:
            return json.load(f)
    fallback = Path("config.json")
    if fallback.exists():
        with open(fallback) as f:
            return json.load(f)
    return dict(DEFAULT_CONFIG)


def main() -> None:
    load_dotenv()

    parser = argparse.ArgumentParser(
        description="Generate dummy survey data using LLM roleplay"
    )

    parser.add_argument(
        "--config",
        type=str,
        default=None,
        help="Path to config.json (defaults to ./config.json)",
    )

    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--study",
        type=str,
        default=None,
        help="Path to study.json for multi-survey mode",
    )
    mode_group.add_argument(
        "--survey",
        type=str,
        default=None,
        help="Path to single survey JSON file (single-survey mode)",
    )

    parser.add_argument("--demographics", type=str, default=None)
    parser.add_argument("--count", type=int, default=None)
    parser.add_argument("--concurrency", type=int, default=None)
    parser.add_argument("--model", type=str, default=None)
    parser.add_argument("--temperature", type=float, default=None)
    parser.add_argument("--max-retries", type=int, default=None)
    parser.add_argument("--output", type=str, default=None)
    parser.add_argument("--api-key", type=str, default=None)
    parser.add_argument("--base-url", type=str, default=None)
    parser.add_argument("--web", action="store_true", help="Launch web UI instead of CLI")
    parser.add_argument("--host", type=str, default="0.0.0.0", help="Web UI host (default: 0.0.0.0)")
    parser.add_argument("--port", type=int, default=8080, help="Web UI port (default: 8080)")

    args = parser.parse_args()

    if args.web:
        from src.web.app import run_web
        run_web(host=args.host, port=args.port)
        return

    config = load_config(args.config)

    model = args.model or config.get("model", DEFAULT_CONFIG["model"])
    temperature = args.temperature if args.temperature is not None else config.get("temperature", DEFAULT_CONFIG["temperature"])
    max_retries = args.max_retries or config.get("max_retries", DEFAULT_CONFIG["max_retries"])
    concurrency = args.concurrency or config.get("concurrency", DEFAULT_CONFIG["concurrency"])
    count = args.count or config.get("count", DEFAULT_CONFIG["count"])
    output_dir = args.output or config.get("output_dir", DEFAULT_CONFIG["output_dir"])
    demographics = args.demographics or config.get("demographics", DEFAULT_CONFIG["demographics"])
    base_url = args.base_url or config.get("base_url", DEFAULT_CONFIG["base_url"])

    common_kwargs = dict(
        demographics_path=demographics,
        count=count,
        concurrency=concurrency,
        model=model,
        temperature=temperature,
        max_retries=max_retries,
        output_dir=output_dir,
        api_key=args.api_key,
        base_url=base_url,
    )

    if args.study:
        asyncio.run(run_study_pipeline(study_path=args.study, **common_kwargs))
    elif args.survey:
        asyncio.run(run_single_pipeline(survey_path=args.survey, **common_kwargs))
    else:
        study_from_config = config.get("study", DEFAULT_CONFIG["study"])
        asyncio.run(run_study_pipeline(study_path=study_from_config, **common_kwargs))


if __name__ == "__main__":
    main()
