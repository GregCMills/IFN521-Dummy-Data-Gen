from __future__ import annotations

from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from src.models.survey import Survey


class GroupAssignment(str, Enum):
    RANDOM_HALF = "random_half"
    EVEN_SPLIT = "even_split"


class StudySurveyRef(BaseModel):
    id: str
    file: str


class GroupConfig(BaseModel):
    surveys: List[str] = []
    demographics: Optional[str] = None


class StudyConfig(BaseModel):
    title: str
    description: Optional[str] = None
    surveys: List[StudySurveyRef]
    sequences: Dict[str, GroupConfig]
    group_assignment: GroupAssignment = GroupAssignment.EVEN_SPLIT

    @classmethod
    def from_file(cls, path: str) -> StudyConfig:
        import json
        with open(path) as f:
            data = json.load(f)

        if "sequences" in data:
            seq = data["sequences"]
            if isinstance(seq, dict):
                needs_migration = any(
                    isinstance(v, list) for v in seq.values()
                )
                if needs_migration:
                    new_seq = {}
                    for key, val in seq.items():
                        if isinstance(val, list):
                            new_name = key.replace("group_a", "Group A").replace("group_b", "Group B")
                            new_seq[new_name] = {"surveys": val}
                        else:
                            new_seq[key] = val
                    data["sequences"] = new_seq

        return cls(**data)

    def load_surveys(self, study_dir: Path) -> Dict[str, Survey]:
        surveys: dict[str, Survey] = {}
        for ref in self.surveys:
            survey_path = study_dir / ref.file
            with open(survey_path) as f:
                import json
                survey_data = json.load(f)
            if "id" not in survey_data:
                survey_data["id"] = ref.id
            surveys[ref.id] = Survey.from_raw(survey_data)
        return surveys

    def get_sequence(self, group: str) -> List[str]:
        gc = self.sequences.get(group)
        return gc.surveys if gc else []

    def get_group_names(self) -> List[str]:
        return list(self.sequences.keys())

    def get_group_demographics(self, group: str) -> Optional[str]:
        gc = self.sequences.get(group)
        return gc.demographics if gc else None
