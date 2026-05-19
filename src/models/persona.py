from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Optional, Union

from pydantic import BaseModel, Field


class DemographicMode(str, Enum):
    SAMPLE = "sample"
    WEIGHTED_SAMPLE = "weighted_sample"
    WEIGHTED_NUMERIC = "weighted_numeric"
    RANDOM_RANGE = "random_range"
    RANDOM_INT = "random_int"
    COMBINE = "combine"
    PICK_COMBINE = "pick_combine"
    FIXED_POOL = "fixed_pool"
    CONSTANT = "constant"


class Distribution(str, Enum):
    UNIFORM = "uniform"
    NORMAL = "normal"
    SKEWED = "skewed"


class SampleConfig(BaseModel):
    mode: DemographicMode = DemographicMode.SAMPLE
    values: List[Any]


class WeightedSampleConfig(BaseModel):
    mode: DemographicMode = DemographicMode.WEIGHTED_SAMPLE
    values: Dict[str, float]


class WeightedNumericConfig(BaseModel):
    mode: DemographicMode = DemographicMode.WEIGHTED_NUMERIC
    values: Dict[str, float]
    is_int: bool = True


class RandomRangeConfig(BaseModel):
    mode: DemographicMode = DemographicMode.RANDOM_RANGE
    min: float
    max: float
    decimal_places: int = 1
    distribution: Distribution = Distribution.UNIFORM
    mean: Optional[float] = None
    std: Optional[float] = None
    skew: Optional[float] = None


class RandomIntConfig(BaseModel):
    mode: DemographicMode = DemographicMode.RANDOM_INT
    min: int
    max: int
    distribution: Distribution = Distribution.UNIFORM
    mean: Optional[float] = None
    std: Optional[float] = None
    skew: Optional[float] = None


class CombineConfig(BaseModel):
    mode: DemographicMode = DemographicMode.COMBINE
    parts: List[List[str]]
    separator: str = ""


class PickCombineConfig(BaseModel):
    mode: DemographicMode = DemographicMode.PICK_COMBINE
    lists: List[List[str]]


class FixedPoolConfig(BaseModel):
    mode: DemographicMode = DemographicMode.FIXED_POOL
    personas: List[Dict[str, Any]]


class ConstantConfig(BaseModel):
    mode: DemographicMode = DemographicMode.CONSTANT
    value: Any


FieldConfig = Union[
    SampleConfig,
    WeightedSampleConfig,
    WeightedNumericConfig,
    RandomRangeConfig,
    RandomIntConfig,
    CombineConfig,
    PickCombineConfig,
    FixedPoolConfig,
    ConstantConfig,
]

MODE_CONFIG_MAP: dict[DemographicMode, type] = {
    DemographicMode.SAMPLE: SampleConfig,
    DemographicMode.WEIGHTED_SAMPLE: WeightedSampleConfig,
    DemographicMode.WEIGHTED_NUMERIC: WeightedNumericConfig,
    DemographicMode.RANDOM_RANGE: RandomRangeConfig,
    DemographicMode.RANDOM_INT: RandomIntConfig,
    DemographicMode.COMBINE: CombineConfig,
    DemographicMode.PICK_COMBINE: PickCombineConfig,
    DemographicMode.FIXED_POOL: FixedPoolConfig,
    DemographicMode.CONSTANT: ConstantConfig,
}


class DemographicsConfig(BaseModel):
    fields: Dict[str, FieldConfig]
    descriptions: Dict[str, Optional[str]] = {}

    @classmethod
    def from_raw(cls, data: dict) -> DemographicsConfig:
        parsed_fields: dict[str, FieldConfig] = {}
        descriptions: dict[str, Optional[str]] = {}
        for field_name, field_data in data.items():
            mode = DemographicMode(field_data["mode"])
            config_cls = MODE_CONFIG_MAP[mode]
            parsed_fields[field_name] = config_cls(**{k: v for k, v in field_data.items() if k != "description"})
            descriptions[field_name] = field_data.get("description")
        return DemographicsConfig(fields=parsed_fields, descriptions=descriptions)


class BigFive(BaseModel):
    openness: float
    conscientiousness: float
    extraversion: float
    agreeableness: float
    neuroticism: float


class Persona(BaseModel):
    attributes: Dict[str, Any]

    def get(self, key: str, default: Any = None) -> Any:
        return self.attributes.get(key, default)

    def format_for_system_prompt(self, descriptions: dict[str, str | None] | None = None) -> str:
        lines = []
        for key, value in self.attributes.items():
            label = key.replace("_", " ").title()
            if isinstance(value, list):
                val_str = ', '.join(str(v) for v in value)
            else:
                val_str = str(value)
            desc = (descriptions or {}).get(key)
            if desc:
                lines.append(f"- {label}: {val_str} — {desc}")
            else:
                lines.append(f"- {label}: {val_str}")
        return "\n".join(lines)

    def big_five_summary(self) -> str:
        trait_keys = ["openness", "conscientiousness", "extraversion", "agreeableness", "neuroticism"]
        parts = []
        for key in trait_keys:
            val = self.attributes.get(key)
            if val is not None:
                parts.append(f"{key}={val}/5")
        if not parts:
            return ""
        return ", ".join(parts)
