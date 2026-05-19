from __future__ import annotations

from typing import Any, Dict, List, Optional, Union

from pydantic import BaseModel, Field, field_validator, model_validator

from src.models.survey import (
    QuestionType,
)


class SurveyResponse(BaseModel):
    responses: Dict[str, Any]

    @classmethod
    def build_model_for_survey(cls, questions: list) -> type:
        annotations: dict[str, Any] = {}
        field_defaults: dict[str, Any] = {}

        for q in questions:
            match q.type:
                case QuestionType.LIKERT_5:
                    annotations[q.id] = int
                    field_defaults[q.id] = Field(ge=1, le=5)
                case QuestionType.LIKERT_7:
                    annotations[q.id] = int
                    field_defaults[q.id] = Field(ge=1, le=7)
                case QuestionType.MULTIPLE_CHOICE:
                    annotations[q.id] = str
                    field_defaults[q.id] = Field()
                case QuestionType.CHECKBOX:
                    annotations[q.id] = list[str]
                    field_defaults[q.id] = Field()
                case QuestionType.RANK:
                    annotations[q.id] = list[str]
                    field_defaults[q.id] = Field()
                case QuestionType.OPEN_TEXT:
                    annotations[q.id] = str
                    field_defaults[q.id] = Field(min_length=10)
                case QuestionType.YES_NO:
                    annotations[q.id] = bool
                    field_defaults[q.id] = Field()
                case QuestionType.INTEGER:
                    annotations[q.id] = int
                    field_defaults[q.id] = Field(ge=q.min, le=q.max)
                case QuestionType.NPS:
                    annotations[q.id] = int
                    field_defaults[q.id] = Field(ge=0, le=10)

        namespace = {"__annotations__": annotations, **field_defaults}

        for q in questions:
            if q.type == QuestionType.MULTIPLE_CHOICE:
                options = q.options

                def _mc_validator(v: str, _opts=tuple(options)) -> str:
                    if v not in _opts:
                        raise ValueError(f"Must be one of: {_opts}")
                    return v

                namespace[f"_validate_{q.id}"] = field_validator(q.id)(_mc_validator)

            elif q.type == QuestionType.CHECKBOX:
                options = q.options

                def _cb_validator(v: list, _opts=tuple(options)) -> list:
                    invalid = [x for x in v if x not in _opts]
                    if invalid:
                        raise ValueError(f"Invalid options: {invalid}. Must be from: {_opts}")
                    if not v:
                        raise ValueError("Must select at least one option")
                    return v

                namespace[f"_validate_{q.id}"] = field_validator(q.id)(_cb_validator)

            elif q.type == QuestionType.RANK:
                options = q.options

                def _rank_validator(v: list, _opts=tuple(options)) -> list:
                    expected = set(_opts)
                    provided = set(v)
                    if expected != provided:
                        missing = expected - provided
                        extra = provided - expected
                        parts = []
                        if missing:
                            parts.append(f"missing: {missing}")
                        if extra:
                            parts.append(f"extra: {extra}")
                        raise ValueError(f"Must contain exactly these items. {', '.join(parts)}")
                    return v

                namespace[f"_validate_{q.id}"] = field_validator(q.id)(_rank_validator)

        model = type("DynamicSurveyResponse", (BaseModel,), namespace)
        return model


class SurveyResponseRecord(BaseModel):
    survey_id: str
    system_prompt: str
    responses: Dict[str, Any]


class PersonaRecord(BaseModel):
    response_id: int
    group: str
    persona: Dict[str, Any]
    surveys: List[SurveyResponseRecord]
