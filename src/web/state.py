from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from src.models.persona import DemographicsConfig
from src.models.response import PersonaRecord
from src.models.study import StudyConfig
from src.models.survey import Survey

DEFAULTS_DIR = Path(__file__).resolve().parent.parent.parent / "data"


@dataclass
class SessionState:
    settings: dict[str, Any] = field(default_factory=dict)
    study: dict[str, Any] = field(default_factory=dict)
    surveys: dict[str, dict[str, Any]] = field(default_factory=dict)
    demographics: dict[str, dict[str, Any]] = field(default_factory=dict)
    results: list[dict[str, Any]] = field(default_factory=list)
    heart_rate_groups: dict[str, list[list[dict[str, Any]]]] = field(default_factory=dict)
    heart_rate_sequence_names: dict[str, list[str]] = field(default_factory=dict)
    heart_rate_config: dict[str, Any] = field(default_factory=dict)
    heart_rate_results: dict[str, Any] | None = None
    _hr_batch_result: Any = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "settings": self.settings,
            "study": self.study,
            "surveys": self.surveys,
            "demographics": self.demographics,
            "results": self.results,
            "heart_rate_groups": self.heart_rate_groups,
            "heart_rate_sequence_names": self.heart_rate_sequence_names,
            "heart_rate_config": self.heart_rate_config,
            "heart_rate_results": self.heart_rate_results,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SessionState:
        demographics = data.get("demographics", {})
        demographics = cls._migrate_demographics(demographics)

        heart_rate_groups = cls._migrate_heart_rate_groups(data)

        return cls(
            settings=data.get("settings", {}),
            study=data.get("study", {}),
            surveys=data.get("surveys", {}),
            demographics=demographics,
            results=data.get("results", []),
            heart_rate_groups=heart_rate_groups,
            heart_rate_sequence_names=data.get("heart_rate_sequence_names", {}),
            heart_rate_config=data.get("heart_rate_config", {}),
            heart_rate_results=data.get("heart_rate_results"),
        )

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2, ensure_ascii=False)

    @classmethod
    def from_json(cls, json_str: str) -> SessionState:
        return cls.from_dict(json.loads(json_str))

    def to_parsed_objects(self) -> tuple[StudyConfig, dict[str, Survey], dict[str, DemographicsConfig]]:
        study_data = self._migrate_study(self.study)
        study = StudyConfig(**study_data)
        surveys = {
            sid: Survey.from_raw(sdata)
            for sid, sdata in self.surveys.items()
        }
        demographics_map = {
            name: DemographicsConfig.from_raw(ddata)
            for name, ddata in self.demographics.items()
        }
        return study, surveys, demographics_map

    @staticmethod
    def _migrate_demographics(demographics: Any) -> dict[str, dict[str, Any]]:
        if not demographics:
            return {}
        if isinstance(demographics, dict):
            first_val = next(iter(demographics.values()), None)
            if isinstance(first_val, dict) and "mode" in first_val:
                return {"Default": demographics}
            if isinstance(first_val, dict):
                return demographics
        return {"Default": demographics} if isinstance(demographics, dict) else {}

    @staticmethod
    def _migrate_heart_rate_groups(data: dict[str, Any]) -> dict[str, list[list[dict[str, Any]]]]:
        if "heart_rate_groups" in data and data["heart_rate_groups"]:
            groups = data["heart_rate_groups"]
            migrated = {}
            for name, value in groups.items():
                if value and isinstance(value[0], dict) and "time_seconds" in value[0]:
                    migrated[name] = [[SessionState._migrate_event(ev) for ev in value]]
                elif isinstance(value, list) and value and isinstance(value[0], list):
                    migrated[name] = [
                        [SessionState._migrate_event(ev) for ev in seq]
                        for seq in value
                    ]
                else:
                    migrated[name] = value
            return migrated

        if "heart_rate_events" in data and data["heart_rate_events"]:
            old_events = data["heart_rate_events"]
            return {"Group A": [[SessionState._migrate_event(ev) for ev in old_events]]}

        return SessionState._default_heart_rate_groups()

    @staticmethod
    def _migrate_event(ev: dict[str, Any]) -> dict[str, Any]:
        ev = dict(ev)
        if "stress_level" in ev and "stress_amplitude" not in ev:
            level_map = {"low": 8.0, "medium": 15.0, "high": 35.0}
            ev["stress_amplitude"] = level_map.get(ev.get("stress_level", "medium"), 15.0)
            del ev["stress_level"]
        return ev

    @staticmethod
    def _migrate_study(study: dict) -> dict:
        study = dict(study)
        seq = study.get("sequences", {})
        if not seq:
            return study

        needs_migration = any(isinstance(v, list) for v in seq.values())
        if not needs_migration:
            return study

        new_seq = {}
        for key, val in seq.items():
            if isinstance(val, list):
                new_name = key.replace("group_a", "Group A").replace("group_b", "Group B")
                new_seq[new_name] = {"surveys": val, "demographics": None}
            else:
                new_seq[key] = val
        study["sequences"] = new_seq
        return study

    def get_group_names(self) -> list[str]:
        return list(self.study.get("sequences", {}).keys())

    def has_results(self) -> bool:
        return len(self.results) > 0

    def get_survey_ids(self) -> list[str]:
        return list(self.surveys.keys())

    def get_heart_rate_group_names(self) -> list[str]:
        return list(self.heart_rate_groups.keys())

    @classmethod
    def get_defaults(cls) -> SessionState:
        data_dir = DEFAULTS_DIR

        with open(data_dir / "study.json") as f:
            study_data = json.load(f)

        surveys_data: dict[str, dict] = {}
        for ref in study_data.get("surveys", []):
            survey_path = data_dir / ref["file"]
            with open(survey_path) as f:
                surveys_data[ref["id"]] = json.load(f)

        with open(data_dir / "demographics.json") as f:
            demographics_data = json.load(f)

        settings = {
            "model": "google/gemini-3-flash-preview",
            "temperature": 1.0,
            "count": 50,
            "concurrency": 10,
            "max_retries": 3,
            "base_url": "https://openrouter.ai/api/v1",
        }

        return cls(
            settings=settings,
            study=study_data,
            surveys=surveys_data,
            demographics={"Default": demographics_data},
            results=[],
            heart_rate_groups=cls._default_heart_rate_groups(),
            heart_rate_config=cls._default_heart_rate_config(),
        )

    @staticmethod
    def _default_heart_rate_groups() -> dict[str, list[list[dict[str, Any]]]]:
        return {
            "Group A": [
                [
                    {"name": "Vehicle starts", "stress_amplitude": 8.0, "time_seconds": 5},
                    {"name": "Encounters hazard", "stress_amplitude": 20.0, "time_seconds": 40},
                    {"name": "Emergency braking", "stress_amplitude": 40.0, "time_seconds": 55},
                    {"name": "Hazard cleared", "stress_amplitude": 8.0, "time_seconds": 70},
                ],
            ],
            "Group B": [
                [
                    {"name": "Vehicle starts", "stress_amplitude": 8.0, "time_seconds": 5},
                    {"name": "Light traffic merge", "stress_amplitude": 10.0, "time_seconds": 25},
                    {"name": "Pedestrian crossing", "stress_amplitude": 25.0, "time_seconds": 50},
                    {"name": "Route complete", "stress_amplitude": 5.0, "time_seconds": 80},
                ],
            ],
        }

    @staticmethod
    def _default_heart_rate_config() -> dict[str, Any]:
        return {
            "duration_seconds": 120,
            "count": 50,
            "demographics_profile": "Default",
            "noise_sigma": 2.0,
            "rsa_amplitude": 4.0,
            "rsa_freq_hz": 0.25,
            "mayer_amplitude": 2.0,
            "rise_rate": 0.3,
            "decay_rate": 0.05,
            "onset_delay": 2.0,
            "sample_rate_hz": 1.0,
            "smooth": True,
            "preview_downsample": 200,
        }
