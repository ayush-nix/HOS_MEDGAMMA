"""Statement of Case (SoC) schemas."""
from typing import List, Optional, TypedDict, Dict
from pydantic import BaseModel, Field


class DetailedJustification(BaseModel):
    """Detailed justification for procurement."""
    background: str = Field(
        description="Provide a comprehensive background for the procurement need. Explain the context and what led to this requirement."
    )
    objectives: str = Field(
        description="Clearly state the primary and secondary objectives of this procurement. What specific goals will be achieved?"
    )
    scope: str = Field(
        description="Define the scope of the items or services being procured. What are the boundaries and key deliverables?"
    )
    timeline: str = Field(
        description="Propose a realistic and detailed timeline for the entire procurement process, from initiation to delivery/completion."
    )
    benefits_envisaged: str = Field(
        description="Describe the tangible and intangible benefits that are expected from this procurement."
    )


class StatementOfCase(BaseModel):
    """Statement of Case data model."""
    initiating_unit: Optional[str] = Field(
        None, description="The Unit, Directorate, or Office that is initiating the SoC."
    )
    item_name: Optional[str] = Field(
        None,
        description="The specific name of the item(s) or service(s) being procured.",
    )
    procurement_authority: Optional[str] = Field(
        None,
        description="The authority sanctioning this procurement (e.g., 'Ministry of Defence, Procurement Division').",
    )
    heading: Optional[str] = Field(
        None, description="The official HEADING for the procurement case file."
    )
    grant: Optional[str] = Field(
        None,
        description="The specific GRANT or financial head under which this procurement is budgeted.",
    )
    broad_purpose: Optional[str] = Field(
        None,
        description="A detailed, AI-generated paragraph explaining the broad purpose of the items/services being procured.",
    )
    detailed_justification: Optional[DetailedJustification] = Field(
        None,
        description="A detailed, AI-generated justification for the procurement, including background, objectives, scope, timeline, and benefits.",
    )


class AgentState(TypedDict):
    """Agent state for conversation management."""
    user_prompt: str
    doc_content: str
    extracted_data: StatementOfCase
    missing_fields: List[str]
    questions_for_user: List[str]
    final_output: Optional[StatementOfCase]
    conversation_history: List[Dict[str, str]]  # Track user answers

