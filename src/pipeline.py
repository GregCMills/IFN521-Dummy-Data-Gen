from __future__ import annotations

import asyncio
import csv
import io
import json
import random
from pathlib import Path
from typing import Any, Callable

from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn

from src.models.survey import Survey
from src.models.persona import DemographicsConfig, Persona
from src.models.response import PersonaRecord, SurveyResponseRecord, SurveyResponse
from src.models.study import StudyConfig
from src.persona_generator import generate_batch
from src.llm_client import create_client, generate_response

console = Console()

SYSTEM_PROMPT_TEMPLATE = """You are roleplaying as a real person with the following demographic profile:

{persona_details}

{big_five_section}

Instructions:
- Answer the following survey as this specific person would.
- Be authentic and consistent with your personality, background, and life experience.
- Do not be overly positive or polite unless it fits your personality.
- Give realistic, sometimes messy, sometimes contradictory answers — just like real people do.
- Respond ONLY with the survey answers in the requested format. Do not include any other commentary.
"""

PRIOR_RESPONSES_TEMPLATE = """

Your previous survey responses in this study (stay consistent with these):
{prior_responses}
"""


def build_system_prompt(
    persona: Persona,
    descriptions: dict[str, str | None] | None = None,
    prior_responses: list[SurveyResponseRecord] | None = None,
) -> str:
    persona_details = persona.format_for_system_prompt(descriptions=descriptions)
    big_five = persona.big_five_summary()

    big_five_section = ""
    if big_five:
        big_five_section = (
            "Your Big Five personality scores:\n"
            f"{big_five}\n\n"
            "Let these scores influence how you respond. For example:\n"
            "- High neuroticism → more critical, anxious responses\n"
            "- High agreeableness → more cooperative, positive responses\n"
            "- High openness → more creative, varied answers\n"
            "- High conscientiousness → more detailed, thoughtful responses\n"
            "- High extraversion → more enthusiastic, social responses"
        )

    prompt = SYSTEM_PROMPT_TEMPLATE.format(
        persona_details=persona_details,
        big_five_section=big_five_section,
    )

    if prior_responses:
        prior_text_parts = []
        for pr in prior_responses:
            prior_text_parts.append(f"Survey '{pr.survey_id}':")
            for k, v in pr.responses.items():
                prior_text_parts.append(f"  {k}: {v}")
        prompt += PRIOR_RESPONSES_TEMPLATE.format(
            prior_responses="\n".join(prior_text_parts)
        )

    return prompt


async def process_persona(
    client,
    persona: Persona,
    surveys: dict[str, Survey],
    sequence: list[str],
    index: int,
    semaphore: asyncio.Semaphore,
    model: str,
    group: str,
    descriptions: dict[str, str | None] | None = None,
    temperature: float = 0.8,
    max_retries: int = 3,
) -> PersonaRecord:
    response_models = {
        sid: SurveyResponse.build_model_for_survey(surveys[sid].questions)
        for sid in sequence
    }

    completed: list[SurveyResponseRecord] = []

    for survey_id in sequence:
        survey = surveys[survey_id]
        response_model = response_models[survey_id]

        system_prompt = build_system_prompt(persona, descriptions=descriptions, prior_responses=completed if completed else None)

        survey_prompt_parts = [
            f"Please complete the following survey.\n",
            survey.format_for_prompt(),
            f"\nRespond with a JSON object where each key is the question ID and each value is your answer.",
        ]
        survey_prompt = "\n".join(survey_prompt_parts)

        async with semaphore:
            result = await generate_response(
                client=client,
                response_model=response_model,
                system_prompt=system_prompt,
                survey_prompt=survey_prompt,
                model=model,
                temperature=temperature,
                max_retries=max_retries,
            )

        completed.append(SurveyResponseRecord(
            survey_id=survey_id,
            system_prompt=system_prompt,
            responses=result.model_dump(),
        ))

    return PersonaRecord(
        response_id=index + 1,
        group=group,
        persona=persona.attributes,
        surveys=completed,
    )


async def run_study_core(
    study: StudyConfig,
    surveys: dict[str, Survey],
    demographics: dict[str, DemographicsConfig],
    count: int,
    concurrency: int = 10,
    model: str = "openai/gpt-4o-mini",
    temperature: float = 0.8,
    max_retries: int = 3,
    api_key: str | None = None,
    base_url: str | None = None,
    on_progress: Callable[[int, int], None] | None = None,
    on_log: Callable[[str], None] | None = None,
) -> list[PersonaRecord]:
    group_names = study.get_group_names()
    if not group_names:
        group_names = ["default"]

    default_demo = next(iter(demographics.values())) if demographics else None

    per_group = count // len(group_names)
    group_assignments: list[str] = []
    for i, name in enumerate(group_names):
        group_assignments.extend([name] * per_group)
    remainder = count - len(group_assignments)
    for i in range(remainder):
        group_assignments.append(group_names[i % len(group_names)])
    random.shuffle(group_assignments)

    all_personas: dict[str, list[Persona]] = {}
    group_demos: dict[str, DemographicsConfig] = {}
    for gn in group_names:
        demo_name = study.get_group_demographics(gn)
        demo = demographics.get(demo_name, default_demo) if demo_name else default_demo
        if demo is None:
            raise ValueError(f"No demographics config found for group '{gn}'")
        group_demos[gn] = demo
        group_count = sum(1 for g in group_assignments if g == gn)
        all_personas[gn] = generate_batch(demo, group_count)

    persona_list: list[tuple[Persona, str]] = []
    for gn in group_names:
        for p in all_personas[gn]:
            persona_list.append((p, gn))
    random.shuffle(persona_list)

    client = create_client(api_key=api_key, base_url=base_url)
    semaphore = asyncio.Semaphore(concurrency)

    total_calls = count * len(study.surveys)
    completed = [0]

    if on_log:
        on_log(f"Running {total_calls} LLM calls ({count} personas x {len(study.surveys)} surveys)...")
    if on_progress:
        on_progress(0, total_calls)

    async def _process(i: int, persona: Persona, group: str) -> PersonaRecord:
        sequence = study.get_sequence(group)
        record = await process_persona(
            client, persona, surveys, sequence, i, semaphore, model, group,
            descriptions=group_demos[group].descriptions,
            temperature=temperature, max_retries=max_retries,
        )
        completed[0] += len(sequence)
        if on_progress:
            on_progress(completed[0], total_calls)
        if on_log:
            on_log(f"Persona {i+1}/{count} (Group {group.upper()}) complete")
        return record

    tasks = [_process(i, p, g) for i, (p, g) in enumerate(persona_list)]
    results = await asyncio.gather(*tasks)

    if on_log:
        on_log(f"Done! Generated {count} persona responses.")

    return results


async def run_single_core(
    survey: Survey,
    demographics: DemographicsConfig,
    count: int,
    concurrency: int = 10,
    model: str = "openai/gpt-4o-mini",
    temperature: float = 0.8,
    max_retries: int = 3,
    api_key: str | None = None,
    base_url: str | None = None,
    on_progress: Callable[[int, int], None] | None = None,
    on_log: Callable[[str], None] | None = None,
) -> list[PersonaRecord]:
    personas = generate_batch(demographics, count)
    response_model = SurveyResponse.build_model_for_survey(survey.questions)

    client = create_client(api_key=api_key, base_url=base_url)
    semaphore = asyncio.Semaphore(concurrency)

    if on_log:
        on_log(f"Running {count} LLM calls...")
    if on_progress:
        on_progress(0, count)

    completed = [0]

    async def _process(i: int, persona: Persona) -> PersonaRecord:
        system_prompt = build_system_prompt(persona, descriptions=demographics.descriptions)
        survey_prompt = (
            f"Please complete the following survey.\n\n"
            f"{survey.format_for_prompt()}\n\n"
            f"Respond with a JSON object where each key is the question ID and each value is your answer."
        )

        async with semaphore:
            result = await generate_response(
                client=client,
                response_model=response_model,
                system_prompt=system_prompt,
                survey_prompt=survey_prompt,
                model=model,
                temperature=temperature,
                max_retries=max_retries,
            )

        completed[0] += 1
        if on_progress:
            on_progress(completed[0], count)
        if on_log:
            on_log(f"Persona {i+1}/{count} complete")

        return PersonaRecord(
            response_id=i + 1,
            group="single",
            persona=persona.attributes,
            surveys=[SurveyResponseRecord(
                survey_id=survey.id,
                system_prompt=system_prompt,
                responses=result.model_dump(),
            )],
        )

    tasks = [_process(i, p) for i, p in enumerate(personas)]
    results = await asyncio.gather(*tasks)

    if on_log:
        on_log(f"Done! Generated {count} responses.")

    return results


async def run_study_pipeline(
    study_path: str,
    demographics_path: str,
    count: int,
    concurrency: int = 10,
    model: str = "openai/gpt-4o-mini",
    temperature: float = 0.8,
    max_retries: int = 3,
    output_dir: str = "output",
    api_key: str | None = None,
    base_url: str | None = None,
) -> list[PersonaRecord]:
    study_dir = Path(study_path).parent

    study = StudyConfig.from_file(study_path)
    surveys = study.load_surveys(study_dir)

    with open(demographics_path) as f:
        demographics_data = json.load(f)
    demographics = {"Default": DemographicsConfig.from_raw(demographics_data)}

    console.print(f"[bold]Study:[/bold] {study.title}")
    console.print(f"[bold]Surveys:[/bold] {', '.join(s.id for s in study.surveys)}")
    groups_str = " | ".join(f"{g} = {' → '.join(gc.surveys)}" for g, gc in study.sequences.items())
    console.print(f"[bold]Groups:[/bold] {groups_str}")
    console.print(f"[bold]Generating[/bold] {count} personas...\n")

    total_calls = count * len(study.surveys)
    console.print(f"[bold]Running[/bold] {total_calls} LLM calls ({count} personas × {len(study.surveys)} surveys, concurrency={concurrency}, model={model})...\n")

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TaskProgressColumn(),
        TextColumn("{task.completed}/{task.total}"),
        console=console,
    ) as progress:
        task = progress.add_task("Generating responses...", total=total_calls)

        def on_progress(completed: int, total: int) -> None:
            progress.update(task, completed=completed)

        results = await run_study_core(
            study, surveys, demographics, count,
            concurrency=concurrency, model=model, temperature=temperature,
            max_retries=max_retries, api_key=api_key, base_url=base_url,
            on_progress=on_progress,
        )

    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    for survey_id in [s.id for s in study.surveys]:
        survey_records = _extract_survey_records(results, survey_id)

        json_path = out_path / f"{survey_id}_responses.json"
        with open(json_path, "w") as f:
            json.dump(
                [r.model_dump() for r in survey_records],
                f,
                indent=2,
                ensure_ascii=False,
            )
        console.print(f"[green]JSON ({survey_id}):[/green] {json_path}")

        csv_path = out_path / f"{survey_id}_responses.csv"
        _write_csv(survey_records, csv_path)
        console.print(f"[green]CSV ({survey_id}):[/green] {csv_path}")

    return results


async def run_single_pipeline(
    survey_path: str,
    demographics_path: str,
    count: int,
    concurrency: int = 10,
    model: str = "openai/gpt-4o-mini",
    temperature: float = 0.8,
    max_retries: int = 3,
    output_dir: str = "output",
    api_key: str | None = None,
    base_url: str | None = None,
) -> list[PersonaRecord]:
    with open(survey_path) as f:
        survey_data = json.load(f)
    with open(demographics_path) as f:
        demographics_data = json.load(f)

    survey = Survey.from_raw(survey_data)
    demographics = DemographicsConfig.from_raw(demographics_data)

    console.print(f"[bold]Survey:[/bold] {survey.title} ({len(survey.questions)} questions)")
    console.print(f"[bold]Generating[/bold] {count} personas...")
    console.print(f"[bold]Running[/bold] {count} LLM calls (concurrency={concurrency}, model={model})...\n")

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TaskProgressColumn(),
        TextColumn("{task.completed}/{task.total}"),
        console=console,
    ) as progress:
        task = progress.add_task("Generating responses...", total=count)

        def on_progress(completed: int, total: int) -> None:
            progress.update(task, completed=completed)

        results = await run_single_core(
            survey, demographics, count,
            concurrency=concurrency, model=model, temperature=temperature,
            max_retries=max_retries, api_key=api_key, base_url=base_url,
            on_progress=on_progress,
        )

    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    json_path = out_path / f"{survey.id}_responses.json"
    with open(json_path, "w") as f:
        json.dump(
            [r.model_dump() for r in results],
            f,
            indent=2,
            ensure_ascii=False,
        )
    console.print(f"\n[green]JSON output:[/green] {json_path}")

    csv_path = out_path / f"{survey.id}_responses.csv"
    _write_csv(results, csv_path)
    console.print(f"[green]CSV output:[/green] {csv_path}")

    return results


def _extract_survey_records(records: list[PersonaRecord], survey_id: str) -> list[PersonaRecord]:
    extracted = []
    for r in records:
        matching = [sr for sr in r.surveys if sr.survey_id == survey_id]
        if matching:
            extracted.append(PersonaRecord(
                response_id=r.response_id,
                group=r.group,
                persona=r.persona,
                surveys=matching,
            ))
    return extracted


def generate_csv_content(records: list[PersonaRecord]) -> str:
    if not records:
        return ""

    all_persona_keys: list[str] = []
    survey_columns: dict[str, list[str]] = {}

    for r in records:
        for k in r.persona:
            if k not in all_persona_keys:
                all_persona_keys.append(k)
        for sr in r.surveys:
            sid = sr.survey_id
            if sid not in survey_columns:
                survey_columns[sid] = []
            for k in sr.responses:
                if k not in survey_columns[sid]:
                    survey_columns[sid].append(k)

    headers = ["response_id", "group"] + all_persona_keys
    for sid in survey_columns:
        for qid in survey_columns[sid]:
            headers.append(f"{sid}__{qid}")

    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=headers)
    writer.writeheader()

    for r in records:
        row: dict[str, Any] = {
            "response_id": r.response_id,
            "group": r.group,
        }
        row.update(r.persona)
        for sr in r.surveys:
            for k, v in sr.responses.items():
                col = f"{sr.survey_id}__{k}"
                if isinstance(v, list):
                    row[col] = "; ".join(str(x) for x in v)
                else:
                    row[col] = v
        writer.writerow(row)

    return output.getvalue()


def generate_subjects_csv(records: list[PersonaRecord]) -> str:
    if not records:
        return ""

    all_persona_keys: list[str] = []
    for r in records:
        for k in r.persona:
            if k not in all_persona_keys:
                all_persona_keys.append(k)

    headers = ["response_id", "group"] + all_persona_keys

    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=headers)
    writer.writeheader()

    for r in records:
        row: dict[str, Any] = {
            "response_id": r.response_id,
            "group": r.group,
        }
        row.update(r.persona)
        writer.writerow(row)

    return output.getvalue()


def _write_csv(records: list[PersonaRecord], path: Path) -> None:
    content = generate_csv_content(records)
    with open(path, "w", newline="", encoding="utf-8") as f:
        f.write(content)
