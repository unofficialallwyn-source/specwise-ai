"""Pydantic models describing the structured output of each SpecWise AI step.

Every LLM response is validated against one of these models before it enters
the graph state, so malformed or incomplete output is caught early.
"""

from typing import List

from pydantic import BaseModel, Field


class Requirement(BaseModel):
    """A single functional or non-functional requirement."""

    id: str = Field(description="Requirement id such as FR-1 or NFR-1.")
    text: str = Field(description="The requirement, written as one clear sentence.")


class ExtractionResult(BaseModel):
    feature_summary: str = Field(description="One concise paragraph summarising the feature.")
    functional_requirements: List[Requirement]
    non_functional_requirements: List[Requirement]


class RolesResult(BaseModel):
    identified_roles: List[str]


class Epic(BaseModel):
    id: str = Field(description="Epic id such as EP-1.")
    title: str = Field(description="Short epic title.")
    requirement_ids: List[str] = Field(description="Ids of the functional requirements this epic covers.")


class EpicsResult(BaseModel):
    epics: List[Epic]


class UserStory(BaseModel):
    id: str = Field(description="Story id such as US-1.")
    epic_id: str = Field(description="Id of the epic this story belongs to.")
    role: str = Field(description="The user role, for example customer.")
    want: str = Field(description="The capability the role wants.")
    benefit: str = Field(description="Why the role wants it.")


class UserStoriesResult(BaseModel):
    user_stories: List[UserStory]


class StoryAcceptanceCriteria(BaseModel):
    story_id: str = Field(description="Id of the user story these criteria belong to.")
    criteria: List[str] = Field(description="Testable criteria, preferably Given/When/Then.")


class AcceptanceCriteriaResult(BaseModel):
    acceptance_criteria: List[StoryAcceptanceCriteria]


class OpenQuestionsResult(BaseModel):
    open_questions: List[str]


class RiskAssumptionResult(BaseModel):
    assumptions: List[str]
    risks: List[str]
    dependencies: List[str]


class TestScenario(BaseModel):
    __test__ = False  # Not a pytest test class.

    id: str = Field(description="Test scenario id such as TS-1.")
    title: str = Field(description="What the scenario tests.")
    story_ids: List[str] = Field(description="Ids of the user stories this scenario covers.")


class TestScenariosResult(BaseModel):
    __test__ = False  # Not a pytest test class.

    test_scenarios: List[TestScenario]
