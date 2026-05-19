from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class HREvent(BaseModel):
    name: str
    stress_amplitude: float = 15.0
    time_seconds: float


class HeartRateGenerationConfig(BaseModel):
    duration_seconds: int = 120
    sample_rate_hz: float = 1.0
    noise_sigma: float = 2.0
    rsa_amplitude: float = 4.0
    rsa_freq_hz: float = 0.25
    mayer_amplitude: float = 2.0
    rise_rate: float = 0.3
    decay_rate: float = 0.05
    onset_delay: float = 2.0
    resting_hr_male_mean: float = 71.0
    resting_hr_female_mean: float = 73.0
    resting_hr_nonbinary_mean: float = 72.0
    resting_hr_std: float = 10.0
    resting_hr_min: float = 50.0
    resting_hr_max: float = 100.0


class HeartRateOutputRecord(BaseModel):
    subject_id: int
    group_name: str = "Group A"
    sequence_name: str = "Sequence 1"
    timestamp_seconds: float
    heart_rate_bpm: float
    resting_hr: float


class HeartRateBatchResult(BaseModel):
    records: list[HeartRateOutputRecord]
    resting_rates: dict[str, float]
    events: list[HREvent]
    config: HeartRateGenerationConfig
    persona_attributes: list[dict]
    group_name: str = "Group A"
    sequence_name: str = "Sequence 1"


class HeartRateMultiGroupResult(BaseModel):
    groups: list[HeartRateBatchResult]
