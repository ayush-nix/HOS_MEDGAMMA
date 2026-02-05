"""SOC service for handling SOC document generation."""
import json
import re
from typing import Dict, Any, List, Optional, TypedDict
from schemas.soc import SOCData
from config import Config
from utils.llm_utils import maybe_llm_generate
from utils.docx_generator import build_soc_doc


class AgentState(TypedDict):
    """Type definition for agent state."""
    user_prompt: str
    doc_content: str
    extracted_data: SOCData
    missing_fields: List[str]
    questions_for_user: List[str]
    final_output: Optional[Dict[str, Any]]
    conversation_history: List[Dict[str, str]]


# Global session storage
SESSIONS: Dict[str, AgentState] = {}


def get_session(session_id: str) -> Optional[AgentState]:
    """Get session state by ID."""
    return SESSIONS.get(session_id)


def save_session(session_id: str, state: AgentState) -> None:
    """Save session state."""
    SESSIONS[session_id] = state


def get_next_questions(session_data: Dict[str, Any]) -> List[str]:
    """Get the next question to ask - only 2 questions total."""
    data = session_data["data"]
    
    # Question 1: Ask for title
    if not data.get("title"):
        return ["What is the title/subject of this SOC document?"]
    
    # Question 2: Ask for comprehensive information (only if title exists and comprehensive_answer doesn't)
    if not data.get("comprehensive_answer"):
        return ["Please provide comprehensive information about your proposal including:\n- Background and current situation\n- What is being proposed (specifications, quantities, deliverables)\n- Why it's necessary (justification, benefits)\n- Financial details (costs, budget requirements)\n- Expected impact and benefits"]
    
    # No more questions - ready to generate
    return []


def is_field_substantial(field: str, value: str) -> bool:
    """Check if the extracted field value is substantial enough."""
    if not value or not isinstance(value, str):
        return False
    
    cleaned_value = value.strip()
    
    if len(cleaned_value) < 3:
        return False
    
    non_substantial = [
        "ok", "yes", "no", "maybe", "i don't know", "idk", "not sure",
        "nothing", "none", "n/a", "na", "tbd", "to be determined",
        "?", "??", "???", "...", "---", "___"
    ]
    
    if cleaned_value.lower() in non_substantial:
        return False
    
    if len(re.sub(r'[^a-zA-Z\s]', '', cleaned_value)) < 3:
        return False
    
    return True


def extract_structured_data(message: str, history: List[Dict[str, str]], session_data: Dict[str, Any] = None, current_question: str = None) -> Dict[str, Any]:
    """Extract structured data from user message using LLM."""
    if not message or not isinstance(message, str):
        return {}
    
    message = message.strip()
    
    if len(message.strip()) < 2:
        return {}
    
    if len(message) > 5000:
        message = message[:5000] + "..."
    
    current_data = session_data.get("data", {}) if session_data else {}
    
    # If title is missing, use the message directly as title (no LLM processing)
    if not current_data.get("title"):
        return {"title": message.strip()}
    
    # If title exists but comprehensive_answer is missing, store the comprehensive answer
    if not current_data.get("comprehensive_answer"):
        return {"comprehensive_answer": message.strip()}
    
    return {}


def generate_detailed_content(data: SOCData) -> Dict[str, str]:
    """Generate detailed content for each section using LLM from comprehensive answer."""
    if not data or not isinstance(data, SOCData):
        return {}
    
    # Check if we have title and comprehensive_answer
    if not data.title or not data.comprehensive_answer:
        return {}
    
    title = (data.title or "SOC Document").strip()
    comprehensive_info = (data.comprehensive_answer or "No information provided").strip()
    
    prompt = f"""
    You are an expert military procurement document writer. Generate comprehensive, professional content for a SOC document based on the user's input.

    **DOCUMENT TITLE:** {title}

    **USER PROVIDED INFORMATION:**
    {comprehensive_info}
    
    Based on the above information, generate comprehensive content for each of these 5 sections:
    
    1. INTRODUCTION (2 PARAGRAPHS):
       - First paragraph: Current situation, background context, and problems being faced
       - Second paragraph: Historical perspective and why this matter requires immediate attention
       - NO SUBPOINTS - Write as 2 complete paragraphs
    
    2. PROPOSAL (1 PARAGRAPH):
       - Single comprehensive paragraph covering: what is being proposed, technical specifications, quantities, deliverables, and implementation approach
       - NO SUBPOINTS - Write as 1 complete paragraph
    
    3. JUSTIFICATION (2 PARAGRAPHS):
       - First paragraph: Why this procurement is necessary and operational requirements
       - Second paragraph: Expected benefits, improvements, and compliance perspective
       - USE SUBPOINTS ONLY IF TRULY NECESSARY (for complex details, multiple items, or breakdowns)
       - Keep it minimal - prefer flowing paragraphs over excessive subpoints
    
    4. FINANCIAL EFFECT (1 PARAGRAPH):
       - Single comprehensive paragraph covering: cost breakdown, market survey, budget allocation, and ROI considerations
       - USE SUBPOINTS ONLY IF TRULY NECESSARY (e.g., itemized costs, specific budget lines)
       - Keep it minimal - prefer flowing paragraphs over excessive subpoints
    
    5. SUMMARY (1 PARAGRAPH):
       - Single comprehensive paragraph covering: key benefits, operational impact, efficiency improvements, and strategic value
       - DO NOT repeat content from above sections
       - NO SUBPOINTS - Write as 1 complete paragraph

    **CRITICAL JSON STRUCTURE:**
    Return a JSON object with this EXACT nested structure for each section:
    
    {{
      "introduction_content": {{
        "points": [
          {{
            "number": "1",
            "text": "First paragraph text (3-5 sentences)",
            "subpoints": []
          }},
          {{
            "number": "2",
            "text": "Second paragraph text (3-5 sentences)",
            "subpoints": []
          }}
        ]
      }},
      "proposal_content": {{
        "points": [
          {{
            "number": "1",
            "text": "Single comprehensive paragraph (5-7 sentences)",
            "subpoints": []
          }}
        ]
      }},
      "justification_content": {{
        "points": [
          {{
            "number": "1",
            "text": "First paragraph text (3-5 sentences)",
            "subpoints": []
          }},
          {{
            "number": "2",
            "text": "Second paragraph text (3-5 sentences)",
            "subpoints": [
              {{
                "number": "2.1",
                "text": "Optional subpoint only if necessary for itemization",
                "subpoints": []
              }}
            ]
          }}
        ]
      }},
      "financial_content": {{
        "points": [
          {{
            "number": "1",
            "text": "Single comprehensive paragraph (5-7 sentences)",
            "subpoints": [
              {{
                "number": "1.1",
                "text": "Optional subpoint only if necessary for cost breakdown",
                "subpoints": []
              }}
            ]
          }}
        ]
      }},
      "summary_content": {{
        "points": [
          {{
            "number": "1",
            "text": "Single comprehensive paragraph (5-7 sentences)",
            "subpoints": []
          }}
        ]
      }}
    }}
    
    **STRICT FORMATTING RULES:**
    - INTRODUCTION: Exactly 2 points (paragraphs), NO subpoints
    - PROPOSAL: Exactly 1 point (paragraph), NO subpoints
    - JUSTIFICATION: Exactly 2 points (paragraphs), subpoints ONLY if necessary (max 2-3 subpoints)
    - FINANCIAL EFFECT: Exactly 1 point (paragraph), subpoints ONLY if necessary (max 2-3 subpoints)
    - SUMMARY: Exactly 1 point (paragraph), NO subpoints
    - Each point MUST have: "number", "text", "subpoints"
    - "subpoints" is always an array (can be empty [])
    - Write substantial paragraphs (3-7 sentences each)
    - Use professional military/government language
    - NO bold formatting, NO markdown, plain text only
    - Subpoints should only be used for specific itemization, not for breaking down narrative flow
    
    Return ONLY valid JSON matching this structure.
    """
    
    try:
        response_str = maybe_llm_generate(prompt, use_json_format=True)
        
        if response_str:
            try:
                if '{' in response_str and '}' in response_str:
                    start_idx = response_str.find('{')
                    end_idx = response_str.rfind('}') + 1
                    json_str = response_str[start_idx:end_idx]
                    generated_content = json.loads(json_str)
                    
                    # Validate nested structure
                    from schemas.soc import SectionContent
                    required_content_fields = ["introduction_content", "proposal_content", 
                                             "justification_content", "financial_content", "summary_content"]
                    
                    validated_content = {}
                    missing_fields = []
                    
                    for field in required_content_fields:
                        if field in generated_content:
                            try:
                                # Validate the nested structure using Pydantic
                                section_content = SectionContent(**generated_content[field])
                                validated_content[field] = section_content.dict()
                            except Exception as e:
                                print(f"Validation error for {field}: {e}")
                                missing_fields.append(field)
                        else:
                            missing_fields.append(field)
                    
                    if not missing_fields:
                        return validated_content
                    else:
                        return _generate_fallback_content(data, validated_content, missing_fields)
                else:
                    return _generate_fallback_content(data, {}, ["introduction_content", "proposal_content", 
                                                                "justification_content", "financial_content", "summary_content"])
            except json.JSONDecodeError as e:
                print(f"JSON decode error: {e}")
                return _generate_fallback_content(data, {}, ["introduction_content", "proposal_content", 
                                                            "justification_content", "financial_content", "summary_content"])
        return _generate_fallback_content(data, {}, ["introduction_content", "proposal_content", 
                                                    "justification_content", "financial_content", "summary_content"])
    except Exception as e:
        print(f"Error in LLM content generation: {e}")
        return _generate_fallback_content(data, {}, ["introduction_content", "proposal_content", 
                                                    "justification_content", "financial_content", "summary_content"])


def _generate_fallback_content(data: SOCData, existing_content: Dict[str, Any], missing_fields: List[str]) -> Dict[str, Any]:
    """Generate fallback content when LLM fails using nested structure."""
    fallback_content = existing_content.copy()
    
    comprehensive_info = data.comprehensive_answer or "No specific information provided"
    user_info_truncated = comprehensive_info[:200]
    
    fallback_templates = {
        "introduction_content": {
            "points": [
                {
                    "number": "1",
                    "text": f"Based on the provided information, this procurement addresses current operational requirements. The current situation necessitates immediate action to address identified gaps and ensure mission readiness. User context: {user_info_truncated}",
                    "subpoints": []
                },
                {
                    "number": "2",
                    "text": "Historical context indicates recurring challenges in this operational area. The matter requires immediate attention to maintain operational readiness and address longstanding deficiencies in capability.",
                    "subpoints": []
                }
            ]
        },
        "proposal_content": {
            "points": [
                {
                    "number": "1",
                    "text": f"The proposed procurement includes equipment and services as specified in the requirement. Technical specifications will be finalized based on operational needs, and quantities and deliverables will be determined through detailed assessment. Implementation will be carried out according to standard military procurement procedures. Details: {user_info_truncated}",
                    "subpoints": []
                }
            ]
        },
        "justification_content": {
            "points": [
                {
                    "number": "1",
                    "text": f"This procurement is justified based on operational requirements and strategic necessity. Current operational challenges require immediate resolution to maintain mission effectiveness. Rationale: {user_info_truncated}",
                    "subpoints": []
                },
                {
                    "number": "2",
                    "text": "The benefits of this procurement outweigh the associated costs. Enhanced capability will improve mission effectiveness, operational efficiency, and long-term readiness. This investment aligns with strategic priorities and addresses critical capability gaps.",
                    "subpoints": []
                }
            ]
        },
        "financial_content": {
            "points": [
                {
                    "number": "1",
                    "text": f"Financial allocation will be made as per standard budgetary procedures. Budget requirements will be assessed based on market rates, and cost-benefit analysis supports the proposed investment. Cost estimates and market survey will be conducted as per procurement guidelines. Financial details: {user_info_truncated}",
                    "subpoints": []
                }
            ]
        },
        "summary_content": {
            "points": [
                {
                    "number": "1",
                    "text": "Expected benefits include improved operational efficiency and enhanced capability across multiple domains. Operational safety and security will be significantly improved, and work efficiency gains are anticipated. This procurement will contribute to overall mission readiness and effectiveness while providing strategic value to the organization.",
                    "subpoints": []
                }
            ]
        }
    }
    
    for field in missing_fields:
        if field in fallback_templates:
            fallback_content[field] = fallback_templates[field]
    
    return fallback_content


def _renumber_subpoints(points: List[Any], parent_number: str) -> None:
    """Recursively renumber subpoints."""
    if not points:
        return
        
    for i, point in enumerate(points, 1):
        new_number = f"{parent_number}.{i}"
        
        # Handle both dict and object
        if isinstance(point, dict):
            point['number'] = new_number
            subpoints = point.get('subpoints', [])
            _renumber_subpoints(subpoints, new_number)
        else:
            point.number = new_number
            _renumber_subpoints(point.subpoints, new_number)


def _renumber_soc_sections(data: SOCData) -> None:
    """Renumber all sections continuously."""
    sections = [
        "introduction_content",
        "proposal_content",
        "justification_content",
        "financial_content",
        "summary_content"
    ]
    
    main_counter = 1
    
    for section_name in sections:
        section = getattr(data, section_name, None)
        if not section:
            continue
            
        # Handle dict vs object for section
        points = []
        if isinstance(section, dict):
            points = section.get('points', [])
        elif hasattr(section, 'points'):
            points = section.points
            
        if not points:
            continue
            
        for point in points:
            new_number = str(main_counter)
            
            if isinstance(point, dict):
                point['number'] = new_number
                _renumber_subpoints(point.get('subpoints', []), new_number)
            else:
                point.number = new_number
                _renumber_subpoints(point.subpoints, new_number)
            
            main_counter += 1


class SOCService:
    """Service class for SOC document generation."""
    
    @staticmethod
    def process_conversation(session_id: str, user_prompt: str) -> Dict[str, Any]:
        """Process user conversation and return response."""
        if not session_id or not isinstance(session_id, str):
            return {"status": "error", "message": "Invalid session ID", "error": "INVALID_SESSION_ID"}
        
        if not user_prompt or not isinstance(user_prompt, str):
            return {"status": "error", "message": "Please provide a valid message", "error": "INVALID_MESSAGE"}

        state = get_session(session_id)
        
        # Initialize new session if needed
        if state is None:
            state: AgentState = AgentState(
                user_prompt=user_prompt,
                doc_content="",
                extracted_data=SOCData(session_id=session_id),
                missing_fields=Config.REQUIRED_FIELDS.copy(),
                questions_for_user=[],
                final_output=None,
                conversation_history=[],
            )
        
        # Process user input (works for both new and existing sessions)
        current_data_dict = state["extracted_data"].dict()
        session_data = {
            "data": current_data_dict,
            "missing_fields": state.get("missing_fields", [])
        }
        
        extracted_data = extract_structured_data(
            user_prompt, 
            state.get("conversation_history", []),
            session_data,
            state.get("questions_for_user", [""])[0] if state.get("questions_for_user") else None
        )
        
        # Update extracted data
        updated_extracted = state["extracted_data"].copy(deep=True)
        fields_updated = []
        
        for field, value in extracted_data.items():
            if field in ["title", "comprehensive_answer"]:
                if isinstance(value, dict):
                    value = str(value)
                elif value is None:
                    value = ""
                else:
                    value = str(value)
                
                if value and value.strip():
                    setattr(updated_extracted, field, value)
                    fields_updated.append(field)
        
        # Update missing fields
        missing_fields_list = state.get("missing_fields", [])
        remaining_missing = [f for f in missing_fields_list if f not in fields_updated]
        
        # Update conversation history
        conversation_history = state.get("conversation_history", [])
        conversation_history.append({"user_input": user_prompt})
        
        state = {
            **state,
            "extracted_data": updated_extracted,
            "missing_fields": remaining_missing,
            "conversation_history": conversation_history,
            "questions_for_user": [],
        }
        
        # If more fields are missing, ask next question
        if remaining_missing:
            next_questions = get_next_questions({"data": updated_extracted.dict(), "required_fields": remaining_missing})
            state["questions_for_user"] = next_questions
            
            if next_questions:
                conversation_history.append({"system_response": next_questions[0]})
                state["conversation_history"] = conversation_history
            
            save_session(session_id, state)
            return {
                "status": "needs_input",
                "missing_fields": state["missing_fields"],
                "questions_for_user": state["questions_for_user"],
            }
        else:
            # All fields complete - generate LLM content
            generated_content = generate_detailed_content(updated_extracted)
            
            if generated_content:
                from schemas.soc import SectionContent
                for field, content in generated_content.items():
                    if hasattr(updated_extracted, field):
                        # Convert dict to SectionContent object
                        if isinstance(content, dict):
                            try:
                                section_content = SectionContent(**content)
                                setattr(updated_extracted, field, section_content)
                            except Exception as e:
                                print(f"Error converting {field} to SectionContent: {e}")
                                # Keep as dict if conversion fails
                                setattr(updated_extracted, field, content)
                        else:
                            setattr(updated_extracted, field, content)
                
                # Renumber sections continuously
                _renumber_soc_sections(updated_extracted)
                
                state["final_output"] = updated_extracted.dict()
                
                try:
                    docx_path = build_soc_doc(updated_extracted)
                    state["generated_docx"] = docx_path
                except Exception as e:
                    print(f"Error generating DOCX: {e}")
                    state["docx_error"] = str(e)
            
            save_session(session_id, state)
            return {
                "status": "complete", 
                "final_output": state["final_output"] if state["final_output"] else None,
                "docx_path": state.get("generated_docx"),
            }

