from __future__ import annotations

import math
import random
from typing import Any

from src.models.persona import (
    CombineConfig,
    ConstantConfig,
    DemographicsConfig,
    DemographicMode,
    Distribution,
    FixedPoolConfig,
    Persona,
    PickCombineConfig,
    RandomIntConfig,
    RandomRangeConfig,
    SampleConfig,
    WeightedNumericConfig,
    WeightedSampleConfig,
)


def _weighted_choice(values: dict[str, float]) -> str:
    keys = list(values.keys())
    weights = list(values.values())
    return random.choices(keys, weights=weights, k=1)[0]


def _weighted_numeric_choice(config: WeightedNumericConfig) -> float | int:
    keys = list(config.values.keys())
    weights = list(config.values.values())
    chosen = random.choices(keys, weights=weights, k=1)[0]
    lo, hi = _parse_numeric_range(chosen)
    result = random.uniform(lo, hi) if lo != hi else lo
    return int(round(result)) if config.is_int else round(result, 1)


def _parse_numeric_range(key: str) -> tuple[float, float]:
    key = key.strip()
    if "-" in key:
        parts = key.split("-", 1)
        try:
            lo = float(parts[0].strip())
            hi = float(parts[1].strip())
            if lo <= hi:
                return lo, hi
        except ValueError:
            pass
    try:
        val = float(key)
        return val, val
    except ValueError:
        return 0.0, 0.0


def generate_single(config: DemographicsConfig) -> Persona:
    attributes: dict[str, Any] = {}
    for field_name, field_config in config.fields.items():
        attributes[field_name] = _generate_field(field_config)
    return Persona(attributes=attributes)


def _generate_field(config: Any) -> Any:
    match config.mode:
        case DemographicMode.SAMPLE:
            return random.choice(config.values)
        case DemographicMode.WEIGHTED_SAMPLE:
            return _weighted_choice(config.values)
        case DemographicMode.WEIGHTED_NUMERIC:
            return _weighted_numeric_choice(config)
        case DemographicMode.RANDOM_RANGE:
            value = _sample_range(config)
            return round(value, config.decimal_places)
        case DemographicMode.RANDOM_INT:
            return _sample_int(config)
        case DemographicMode.COMBINE:
            parts = [random.choice(part_list) for part_list in config.parts]
            return config.separator.join(parts)
        case DemographicMode.PICK_COMBINE:
            picked = [random.choice(lst) for lst in config.lists]
            return " ".join(str(p) for p in picked)
        case DemographicMode.FIXED_POOL:
            return random.choice(config.personas)
        case DemographicMode.CONSTANT:
            return config.value


def _sample_range(config: RandomRangeConfig) -> float:
    if config.distribution == Distribution.SKEWED and config.skew is not None:
        return config.min + _sample_beta(config.skew) * (config.max - config.min)
    if config.distribution == Distribution.NORMAL and config.mean is not None and config.std is not None:
        return max(config.min, min(config.max, random.gauss(config.mean, config.std)))
    return random.uniform(config.min, config.max)


def _sample_int(config: RandomIntConfig) -> int:
    if config.distribution == Distribution.SKEWED and config.skew is not None:
        raw = config.min + _sample_beta(config.skew) * (config.max - config.min)
        return max(config.min, min(config.max, round(raw)))
    if config.distribution == Distribution.NORMAL and config.mean is not None and config.std is not None:
        return max(config.min, min(config.max, round(random.gauss(config.mean, config.std))))
    return random.randint(config.min, config.max)


def _sample_beta(skew: float) -> float:
    clamped = max(-0.95, min(0.95, skew))
    alpha = max(0.5, 1.0 - 5.0 * clamped)
    beta = max(0.5, 1.0 + 5.0 * clamped)
    return _random_beta(alpha, beta)


def _random_beta(alpha: float, beta: float) -> float:
    x = _random_gamma(alpha)
    y = _random_gamma(beta)
    return x / (x + y) if (x + y) > 0 else 0.5


def _random_gamma(shape: float) -> float:
    if shape < 1.0:
        return _random_gamma(shape + 1.0) * (random.random() ** (1.0 / shape))
    d = shape - 1.0 / 3.0
    c = 1.0 / math.sqrt(9.0 * d)
    while True:
        while True:
            x = random.gauss(0, 1)
            v = 1.0 + c * x
            if v > 0:
                break
        v = v * v * v
        u = random.random()
        if u < 1.0 - 0.0331 * (x * x) * (x * x):
            return d * v
        if math.log(u) < 0.5 * x * x + d * (1.0 - v + math.log(v)):
            return d * v


def generate_fixed_pool_persona(config: FixedPoolConfig, index: int) -> Persona:
    pool = config.personas
    persona_data = pool[index % len(pool)]
    return Persona(attributes=dict(persona_data))


def generate_batch(config: DemographicsConfig, count: int) -> list[Persona]:
    fixed_pool_fields = {
        name: fc
        for name, fc in config.fields.items()
        if fc.mode == DemographicMode.FIXED_POOL
    }

    if fixed_pool_fields:
        if len(fixed_pool_fields) > 1:
            raise ValueError(
                "Only one field can use 'fixed_pool' mode. "
                f"Found: {list(fixed_pool_fields.keys())}"
            )
        field_name, pool_config = next(iter(fixed_pool_fields.items()))
        if len(pool_config.personas) < count:
            print(
                f"Warning: fixed_pool has {len(pool_config.personas)} personas "
                f"but {count} requested. Personas will repeat."
            )
        remaining_fields = {
            name: fc
            for name, fc in config.fields.items()
            if fc.mode != DemographicMode.FIXED_POOL
        }
        remaining_config = DemographicsConfig(fields=remaining_fields)

        personas = []
        for i in range(count):
            persona = generate_fixed_pool_persona(pool_config, i)
            if remaining_fields:
                extras = generate_single(remaining_config)
                persona.attributes.update(extras.attributes)
            personas.append(persona)
        return personas

    return [generate_single(config) for _ in range(count)]
