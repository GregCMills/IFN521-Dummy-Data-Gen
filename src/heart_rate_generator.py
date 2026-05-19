from __future__ import annotations

import csv
import io
import math
import random
from typing import Callable

from src.models.heart_rate import (
    HeartRateBatchResult,
    HeartRateGenerationConfig,
    HeartRateMultiGroupResult,
    HeartRateOutputRecord,
    HREvent,
)
from src.models.persona import DemographicsConfig, Persona
from src.persona_generator import generate_batch


def generate_resting_hr(
    persona: Persona,
    config: HeartRateGenerationConfig,
) -> float:
    gender_raw = str(persona.get("gender", "")).lower()
    if "female" in gender_raw:
        mean = config.resting_hr_female_mean
    elif "non" in gender_raw or "other" in gender_raw:
        mean = config.resting_hr_nonbinary_mean
    else:
        mean = config.resting_hr_male_mean

    age = persona.get("age")
    if isinstance(age, (int, float)):
        if age < 25:
            mean += 2.0
        elif age > 50:
            mean -= 1.5

    hr = random.gauss(mean, config.resting_hr_std)
    return round(max(config.resting_hr_min, min(config.resting_hr_max, hr)), 1)


def _stress_response(
    t: float,
    event: HREvent,
    amplitude: float,
    config: HeartRateGenerationConfig,
) -> float:
    dt = t - event.time_seconds - config.onset_delay
    if dt <= 0:
        return 0.0
    alpha = config.decay_rate
    beta = config.rise_rate
    return amplitude * (math.exp(-alpha * dt) - math.exp(-beta * dt))


def _sample_amplitude(stress_amplitude: float) -> float:
    variation = stress_amplitude * 0.2
    return random.uniform(stress_amplitude - variation, stress_amplitude + variation)


def generate_person_timeseries(
    resting_hr: float,
    events: list[HREvent],
    config: HeartRateGenerationConfig,
    group_name: str = "Group A",
    sequence_name: str = "Sequence 1",
    subject_id: int = 0,
) -> list[HeartRateOutputRecord]:
    rsa_freq = random.uniform(config.rsa_freq_hz * 0.8, config.rsa_freq_hz * 1.2)
    rsa_amp = random.uniform(config.rsa_amplitude * 0.7, config.rsa_amplitude * 1.3)
    rsa_phase = random.uniform(0, 2 * math.pi)
    mayer_amp = random.uniform(config.mayer_amplitude * 0.7, config.mayer_amplitude * 1.3)
    mayer_phase = random.uniform(0, 2 * math.pi)

    event_amplitudes = [
        _sample_amplitude(ev.stress_amplitude) for ev in events
    ]

    num_samples = int(config.duration_seconds * config.sample_rate_hz)
    records: list[HeartRateOutputRecord] = []

    for i in range(num_samples):
        t = i / config.sample_rate_hz

        stress_sum = sum(
            _stress_response(t, ev, amp, config)
            for ev, amp in zip(events, event_amplitudes)
        )

        rsa = rsa_amp * math.sin(2 * math.pi * rsa_freq * t + rsa_phase)
        mayer = mayer_amp * math.sin(2 * math.pi * 0.1 * t + mayer_phase)
        noise = random.gauss(0, config.noise_sigma)

        hr = resting_hr + stress_sum + rsa + mayer + noise
        hr = max(30.0, min(220.0, hr))

        records.append(
            HeartRateOutputRecord(
                subject_id=subject_id,
                group_name=group_name,
                sequence_name=sequence_name,
                timestamp_seconds=round(t, 2),
                heart_rate_bpm=round(hr, 1),
                resting_hr=resting_hr,
            )
        )

    return records


def generate_heart_rate_batch(
    demographics_config: DemographicsConfig,
    events: list[HREvent],
    config: HeartRateGenerationConfig,
    count: int,
    group_name: str = "Group A",
    sequence_name: str = "Sequence 1",
    on_progress: Callable[[int, int], None] | None = None,
) -> HeartRateBatchResult:
    personas = generate_batch(demographics_config, count)

    resting_rates: dict[str, float] = {}
    all_records: list[HeartRateOutputRecord] = []
    persona_attributes: list[dict] = []

    for idx, persona in enumerate(personas):
        resting = generate_resting_hr(persona, config)
        resting_rates[str(idx)] = resting
        persona_attributes.append(persona.attributes)

        records = generate_person_timeseries(
            resting, events, config, group_name=group_name,
            sequence_name=sequence_name, subject_id=idx,
        )
        all_records.extend(records)

        if on_progress:
            on_progress(idx + 1, count)

    return HeartRateBatchResult(
        records=all_records,
        resting_rates=resting_rates,
        events=events,
        config=config,
        persona_attributes=persona_attributes,
        group_name=group_name,
        sequence_name=sequence_name,
    )


def generate_heart_rate_multi_group(
    demographics_config: DemographicsConfig,
    groups: dict[str, list[list[HREvent]]],
    config: HeartRateGenerationConfig,
    count_per_group: int,
    sequence_names: dict[str, list[str]] | None = None,
    on_progress: Callable[[str, str, int, int], None] | None = None,
) -> HeartRateMultiGroupResult:
    sequence_names = sequence_names or {}
    results: list[HeartRateBatchResult] = []

    for group_name, sequences in groups.items():
        personas = generate_batch(demographics_config, count_per_group)
        resting_rates: dict[str, float] = {}
        persona_attributes: list[dict] = []

        for idx, persona in enumerate(personas):
            resting = generate_resting_hr(persona, config)
            resting_rates[str(idx)] = resting
            persona_attributes.append(persona.attributes)

        for seq_idx, events in enumerate(sequences):
            seq_name = (
                sequence_names.get(group_name, [f"Sequence {i+1}" for i in range(len(sequences))])[seq_idx]
                if seq_idx < len(sequence_names.get(group_name, []))
                else f"Sequence {seq_idx + 1}"
            )

            all_records: list[HeartRateOutputRecord] = []
            for idx, persona in enumerate(personas):
                records = generate_person_timeseries(
                    resting_rates[str(idx)], events, config,
                    group_name=group_name, sequence_name=seq_name, subject_id=idx,
                )
                all_records.extend(records)

                if on_progress:
                    on_progress(group_name, seq_name, idx + 1, count_per_group)

            results.append(HeartRateBatchResult(
                records=all_records,
                resting_rates=resting_rates,
                events=events,
                config=config,
                persona_attributes=persona_attributes,
                group_name=group_name,
                sequence_name=seq_name,
            ))

    return HeartRateMultiGroupResult(groups=results)


def generate_heart_rate_csv(result: HeartRateMultiGroupResult) -> str:
    from collections import defaultdict

    output = io.StringIO()
    writer = csv.writer(output)

    for batch in result.groups:
        by_persona = defaultdict(list)
        for r in batch.records:
            by_persona[r.subject_id].append((r.timestamp_seconds, r.heart_rate_bpm))

        sorted_ids = sorted(by_persona.keys())
        timestamps = sorted(set(r.timestamp_seconds for r in batch.records))

        writer.writerow([f"# Group: {batch.group_name}"])
        writer.writerow(["time_seconds"] + [f"subject_{pid}" for pid in sorted_ids])

        num_steps = max(len(v) for v in by_persona.values()) if by_persona else 0
        for i in range(num_steps):
            row = [timestamps[i] if i < len(timestamps) else ""]
            for pid in sorted_ids:
                vals = by_persona[pid]
                row.append(vals[i][1] if i < len(vals) else "")
            writer.writerow(row)
        writer.writerow([])

    return output.getvalue()


def generate_single_group_csv(batch: HeartRateBatchResult) -> str:
    from collections import defaultdict

    output = io.StringIO()
    writer = csv.writer(output)

    by_persona = defaultdict(list)
    for r in batch.records:
        by_persona[r.subject_id].append((r.timestamp_seconds, r.heart_rate_bpm))

    sorted_ids = sorted(by_persona.keys())
    timestamps = sorted(set(r.timestamp_seconds for r in batch.records))

    writer.writerow(["time_seconds"] + [f"subject_{pid}" for pid in sorted_ids])

    num_steps = max(len(v) for v in by_persona.values()) if by_persona else 0
    for i in range(num_steps):
        row = [timestamps[i] if i < len(timestamps) else ""]
        for pid in sorted_ids:
            vals = by_persona[pid]
            row.append(vals[i][1] if i < len(vals) else "")
        writer.writerow(row)

    return output.getvalue()


def generate_single_group_resting_csv(batch: HeartRateBatchResult) -> str:
    output = io.StringIO()
    writer = csv.writer(output)

    demo_keys = list(batch.persona_attributes[0].keys()) if batch.persona_attributes else []

    header = ["subject_id", "resting_hr"]
    header.extend(demo_keys)
    writer.writerow(header)

    for pid, attrs in enumerate(batch.persona_attributes):
        row = [pid, batch.resting_rates.get(str(pid), 0)]
        for key in demo_keys:
            row.append(attrs.get(key, ""))
        writer.writerow(row)

    return output.getvalue()


def generate_resting_hr_csv(result: HeartRateMultiGroupResult) -> str:
    output = io.StringIO()
    writer = csv.writer(output)

    header_written = False
    for batch in result.groups:
        demo_keys = list(batch.persona_attributes[0].keys()) if batch.persona_attributes else []
        if not header_written:
            header = ["group", "subject_id", "resting_hr"]
            header.extend(demo_keys)
            writer.writerow(header)
            header_written = True

        for pid, attrs in enumerate(batch.persona_attributes):
            row = [batch.group_name, pid, batch.resting_rates.get(str(pid), 0)]
            for key in demo_keys:
                row.append(attrs.get(key, ""))
            writer.writerow(row)

    return output.getvalue()
