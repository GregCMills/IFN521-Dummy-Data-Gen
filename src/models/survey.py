from __future__ import annotations

from enum import Enum
from typing import List, Optional, Union

from pydantic import BaseModel, Field


class QuestionType(str, Enum):
    LIKERT_5 = "likert_5"
    LIKERT_7 = "likert_7"
    MULTIPLE_CHOICE = "multiple_choice"
    CHECKBOX = "checkbox"
    RANK = "rank"
    OPEN_TEXT = "open_text"
    YES_NO = "yes_no"
    INTEGER = "integer"
    NPS = "nps"


class BaseQuestion(BaseModel):
    id: str
    type: QuestionType
    text: str


class Likert5Question(BaseQuestion):
    type: QuestionType = QuestionType.LIKERT_5

    def validation_hint(self) -> str:
        return "Respond with an integer from 1 to 5 where 1=Strongly Disagree, 2=Disagree, 3=Neutral, 4=Agree, 5=Strongly Agree."


class Likert7Question(BaseQuestion):
    type: QuestionType = QuestionType.LIKERT_7

    def validation_hint(self) -> str:
        return "Respond with an integer from 1 to 7 where 1=Strongly Disagree and 7=Strongly Agree."


class MultipleChoiceQuestion(BaseQuestion):
    type: QuestionType = QuestionType.MULTIPLE_CHOICE
    options: List[str]

    def validation_hint(self) -> str:
        return f"Respond with exactly one of: {', '.join(self.options)}."


class CheckboxQuestion(BaseQuestion):
    type: QuestionType = QuestionType.CHECKBOX
    options: List[str]

    def validation_hint(self) -> str:
        return f"Respond with one or more of (as a list): {', '.join(self.options)}."


class RankQuestion(BaseQuestion):
    type: QuestionType = QuestionType.RANK
    options: List[str]

    def validation_hint(self) -> str:
        return f"Rank ALL options from most important to least important. Respond with an ordered list containing exactly these items: {', '.join(self.options)}. Every item must appear exactly once."


class OpenTextQuestion(BaseQuestion):
    type: QuestionType = QuestionType.OPEN_TEXT
    min_words: int = 5
    max_words: int = 100

    def validation_hint(self) -> str:
        return f"Respond with a text answer between {self.min_words} and {self.max_words} words."


class YesNoQuestion(BaseQuestion):
    type: QuestionType = QuestionType.YES_NO

    def validation_hint(self) -> str:
        return "Respond with true or false."


class IntegerQuestion(BaseQuestion):
    type: QuestionType = QuestionType.INTEGER
    min: int = 0
    max: int = 100

    def validation_hint(self) -> str:
        return f"Respond with an integer between {self.min} and {self.max}."


class NPSQuestion(BaseQuestion):
    type: QuestionType = QuestionType.NPS

    def validation_hint(self) -> str:
        return "Respond with an integer from 0 to 10 where 0=Not at all likely and 10=Extremely likely."


Question = Union[
    Likert5Question,
    Likert7Question,
    MultipleChoiceQuestion,
    CheckboxQuestion,
    RankQuestion,
    OpenTextQuestion,
    YesNoQuestion,
    IntegerQuestion,
    NPSQuestion,
]

QUESTION_TYPE_MAP: dict[QuestionType, type] = {
    QuestionType.LIKERT_5: Likert5Question,
    QuestionType.LIKERT_7: Likert7Question,
    QuestionType.MULTIPLE_CHOICE: MultipleChoiceQuestion,
    QuestionType.CHECKBOX: CheckboxQuestion,
    QuestionType.RANK: RankQuestion,
    QuestionType.OPEN_TEXT: OpenTextQuestion,
    QuestionType.YES_NO: YesNoQuestion,
    QuestionType.INTEGER: IntegerQuestion,
    QuestionType.NPS: NPSQuestion,
}


class Survey(BaseModel):
    id: str
    title: str
    description: Optional[str] = None
    context: Optional[str] = None
    questions: List[Question]

    @classmethod
    def from_raw(cls, data: dict) -> Survey:
        parsed_questions: list[Question] = []
        for q in data.get("questions", []):
            q_type = QuestionType(q["type"])
            model_cls = QUESTION_TYPE_MAP[q_type]
            parsed_questions.append(model_cls(**q))
        return Survey(
            id=data.get("id", data["title"].lower().replace(" ", "_")),
            title=data["title"],
            description=data.get("description"),
            context=data.get("context"),
            questions=parsed_questions,
        )

    def format_for_prompt(self) -> str:
        lines = [f"# {self.title}"]
        if self.description:
            lines.append(self.description)
        if self.context:
            lines.append("")
            lines.append(f"Scenario: {self.context}")
        lines.append("")
        for i, q in enumerate(self.questions, 1):
            lines.append(f"Q{i} ({q.id}): {q.text}")
            lines.append(f"  Type: {q.type.value} — {q.validation_hint()}")
            lines.append("")
        return "\n".join(lines)
