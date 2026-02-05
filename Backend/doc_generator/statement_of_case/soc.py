"""SOC workflow nodes and session management."""
import uuid
from typing import List, Optional, Dict, Any
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import JsonOutputParser, PydanticOutputParser
from langchain_ollama import ChatOllama

from config import Config
from schemas.soc import (
    StatementOfCase,
    AgentState,
)

# Initialize the Ollama model with HTTP connection
# Always create new instance with proper configuration
llm = ChatOllama(
    model=Config.MODEL_NAME, 
    format="json", 
    temperature=Config.MODEL_TEMPERATURE, 
    base_url=Config.OLLAMA_BASE_URL
)
print("*****************")
print(llm)

# Global session storage
SESSIONS: Dict[str, AgentState] = {}


def extraction_node(state: AgentState) -> AgentState:
    """Extract required fields from user input and documents."""
    print("--- Running Information Extraction Node ---")
    parser = PydanticOutputParser(pydantic_object=StatementOfCase)

    # Build conversation context from history
    conversation_context = ""
    if state.get("conversation_history"):
        conversation_context = "\n\n**Previous Conversation:**\n"
        for i, entry in enumerate(state["conversation_history"], 1):
            conversation_context += f"{i}. User: {entry.get('user_input', '')}\n"

    prompt_template = ChatPromptTemplate.from_messages(
        [
            (
                "system",
                """You are an expert procurement assistant. Your task is to extract specific details from the user's request, any provided documents, and conversation history to populate a Statement of Case (SoC).
        
        Focus ONLY on extracting the following five fields:
        1.  `initiating_unit`: Unit/Directorate/Office initiating the SoC
        2.  `item_name`: Name of the item(s)/Service being Procured
        3.  `procurement_authority`: Authority for procurement
        4.  `heading`: The HEADING for the case
        5.  `grant`: The GRANT for the budget
        
        If a value for a field cannot be found in the provided text, leave it as NULL or None. Do not invent or infer information for these five fields.
        
        {format_instructions}
        """,
            ),
            (
                "human",
                """Please extract the required information from the following prompt, document content, and conversation history.
        
        **Current User Prompt:**
        {user_prompt}
        
        **Document Content:**
        {doc_content}
        
        {conversation_context}
        """,
            ),
        ]
    )

    chain = prompt_template | llm | parser

    try:
        extracted_data = chain.invoke(
            {
                "user_prompt": state["user_prompt"],
                "doc_content": state["doc_content"],
                "conversation_context": conversation_context,
                "format_instructions": parser.get_format_instructions(),
            }
        )

        missing_fields = []
        required_fields = [
            "initiating_unit",
            "item_name",
            "procurement_authority",
            "heading",
            "grant",
        ]
        for field in required_fields:
            if not getattr(extracted_data, field):
                missing_fields.append(field)

        print(f"Extraction complete. Missing fields: {missing_fields}")

        # Preserve the generated fields from previous runs if any
        if state.get("extracted_data") and state["extracted_data"].broad_purpose:
            extracted_data.broad_purpose = state["extracted_data"].broad_purpose
        if state.get("extracted_data") and state["extracted_data"].detailed_justification:
            extracted_data.detailed_justification = state["extracted_data"].detailed_justification

        return {
            **state,
            "extracted_data": extracted_data,
            "missing_fields": missing_fields,
        }
    except Exception as e:
        print(f"Error during extraction: {e}")

        return {
            **state,
            "extracted_data": StatementOfCase(),
            "missing_fields": [
                "initiating_unit",
                "item_name",
                "procurement_authority",
                "heading",
                "grant",
            ],
        }


def question_generation_node(state: AgentState) -> AgentState:
    """Generate questions for missing fields."""
    print("--- Running Question Generation Node ---")
    if not state["missing_fields"]:
        return {**state, "questions_for_user": []}

    parser = JsonOutputParser()

    # Build conversation context
    conversation_context = ""
    if state.get("conversation_history"):
        conversation_context = "\n\n**Recent Conversation:**\n"
        for entry in state["conversation_history"][-3:]:  # Last 3 exchanges
            conversation_context += f"- User: {entry.get('user_input', '')}\n"
            if entry.get('system_response'):
                conversation_context += f"- System: {entry.get('system_response')}\n"

    # Build context about what's already known
    known_fields = {}
    extracted_data = state.get("extracted_data", StatementOfCase())
    if extracted_data.initiating_unit:
        known_fields["initiating_unit"] = extracted_data.initiating_unit
    if extracted_data.item_name:
        known_fields["item_name"] = extracted_data.item_name
    if extracted_data.procurement_authority:
        known_fields["procurement_authority"] = extracted_data.procurement_authority
    if extracted_data.heading:
        known_fields["heading"] = extracted_data.heading
    if extracted_data.grant:
        known_fields["grant"] = extracted_data.grant

    known_context = ""
    if known_fields:
        known_context = f"\n\n**Already Known Information:**\n"
        for field, value in known_fields.items():
            known_context += f"- {field.replace('_', ' ').title()}: {value}\n"

    prompt_template = ChatPromptTemplate.from_messages(
        [
            (
                "system",
                """You are an expert procurement assistant. Generate ONE clear, specific question for the user to answer.
                
                Focus on asking for ONE missing field at a time. Make the question:
                1. Clear and specific to the field being asked
                2. Contextual based on what's already known
                3. Easy to understand and answer
                4. Professional but conversational tone
                
                Field descriptions:
                - initiating_unit: Unit/Directorate/Office that initiated the procurement
                - item_name: Name of the item(s) or service(s) being procured  
                - procurement_authority: Authority sanctioning this procurement
                - heading: Official HEADING for the procurement case file
                - grant: GRANT or financial head under which this procurement is budgeted
                
                Return JSON: {{ "question": "Your single question here" }}
                """,
            ),
            (
                "human",
                """Generate a question for the FIRST missing field from: {missing_fields}
                
                {known_context}
                {conversation_context}
                
                Ask for the first field in the list: {missing_fields[0]}
                """,
            ),
        ]
    )

    chain = prompt_template | llm | parser

    questions_json = chain.invoke({
        "missing_fields": state["missing_fields"],
        "known_context": known_context,
        "conversation_context": conversation_context,
        "missing_fields[0]": state["missing_fields"][0] if state["missing_fields"] else ""
    })
    
    # Extract single question
    question = questions_json.get("question", "")
    if not question:
        # Fallback question
        field_name = state["missing_fields"][0].replace("_", " ").title()
        question = f"What is the {field_name.lower()}?"
    
    questions = [question]  # Return only one question at a time

    print(f"Generated question: {questions}")
    
    # Store the question in conversation history for context tracking
    conversation_history = state.get("conversation_history", [])
    conversation_history.append({
        "system_response": question
    })
    
    return {
        **state, 
        "questions_for_user": questions,
        "conversation_history": conversation_history
    }


def justification_generation_node(state: AgentState) -> AgentState:
    """Generate final justification and SoC content."""
    print("--- Running Justification Generation Node ---")

    parser = PydanticOutputParser(pydantic_object=StatementOfCase)

    # Build conversation context from history
    conversation_context = ""
    if state.get("conversation_history"):
        conversation_context = "\n\n**Conversation History:**\n"
        for i, entry in enumerate(state["conversation_history"], 1):
            conversation_context += f"{i}. User: {entry.get('user_input', '')}\n"

    prompt_template = ChatPromptTemplate.from_messages(
        [
            (
                "system",
                """You are an expert procurement and strategic writer. Your task is to generate compelling and detailed justifications for a Statement of Case (SoC).
        
        Using all the provided information (initial prompt, document, and conversation history), you must generate:
        1.  `broad_purpose`: A detailed paragraph explaining the overall purpose of the procurement.
        2.  `detailed_justification`: A comprehensive section covering Background, Objectives, Scope, Timeline, and Benefits Envisaged.
        
        Your response must be well-reasoned, professional, and directly related to the provided context.
        Ensure you also include the initial data (`initiating_unit`, `item_name`, etc.) in your final JSON output.
        
        {format_instructions}
        """,
            ),
            (
                "human",
                """Please generate the `broad_purpose` and `detailed_justification` based on the following complete information.
        
        **Initial User Prompt:**
        {user_prompt}
        
        **Document Content:**
        {doc_content}
        
        {conversation_context}
        
        **Final Confirmed Details:**
        - Initiating Unit/Directorate/Office: {initiating_unit}
        - Item/Service Name: {item_name}
        - Procurement Authority: {procurement_authority}
        - Heading: {heading}
        - Grant: {grant}
        """,
            ),
        ]
    )

    chain = prompt_template | llm | parser

    initial_data = state["extracted_data"]

    final_output = chain.invoke(
        {
            "user_prompt": state["user_prompt"],
            "doc_content": state["doc_content"],
            "conversation_context": conversation_context,
            "initiating_unit": initial_data.initiating_unit,
            "item_name": initial_data.item_name,
            "procurement_authority": initial_data.procurement_authority,
            "heading": initial_data.heading,
            "grant": initial_data.grant,
            "format_instructions": parser.get_format_instructions(),
        }
    )

    print("--- Final SoC Generated ---")
    return {**state, "final_output": final_output}


def should_ask_user(state: AgentState) -> str:
    """Determine if user input is needed."""
    print("--- Checking for Missing Information ---")
    if state["missing_fields"]:
        print("Decision: Missing information found. Asking user.")
        return "ask_user"
    else:
        print("Decision: All information present. Proceeding to justification.")
        return "generate_justification"


def classify_answer_to_field(
    answer_text: str, 
    candidate_fields: List[str], 
    current_question: str = None, 
    conversation_history: List[Dict[str, str]] = None
) -> Dict[str, Any]:
    """Intelligently classify user answer and determine if it's appropriate.
    
    Returns:
        {
            "field": str,  # The field this answer maps to
            "is_appropriate": bool,  # Whether the answer is appropriate
            "confidence": float,  # Confidence level (0-1)
            "reason": str  # Reason for the classification
        }
    """
    if not answer_text or not answer_text.strip():
        return {
            "field": candidate_fields[0] if candidate_fields else "",
            "is_appropriate": False,
            "confidence": 0.0,
            "reason": "Empty answer"
        }
    
    # Build conversation context
    conversation_context = ""
    if conversation_history:
        conversation_context = "\n\n**Recent Conversation:**\n"
        for entry in conversation_history[-3:]:  # Last 3 exchanges
            conversation_context += f"- {entry.get('user_input', '')}\n"
    
    # Build field descriptions for better understanding
    field_descriptions = {
        "initiating_unit": "Unit/Directorate/Office that initiated the procurement",
        "item_name": "Name of the item(s) or service(s) being procured",
        "procurement_authority": "Authority sanctioning this procurement",
        "heading": "Official HEADING for the procurement case file",
        "grant": "GRANT or financial head under which this procurement is budgeted"
    }
    
    # Create detailed field options
    field_options = []
    for field in candidate_fields:
        description = field_descriptions.get(field, field)
        field_options.append(f"- {field}: {description}")
    
    options_text = "\n".join(field_options)
    
    prompt = f"""You are an expert procurement assistant. Analyze the user's answer in the context of the specific question being asked.

**CRITICAL: The user is answering this specific question:**
"{current_question or "No specific question provided"}"

**Available Fields to Map To:**
{options_text}

{conversation_context}

**User's Answer:**
"{answer_text}"

**Analysis Rules:**
1. **Question Context is KEY**: The user is answering the specific question above. Use this context to understand what they mean.
2. **Single word answers**: If the question asks for a specific field and the user gives a single word, it's likely answering that question (e.g., "Signals" when asked "Which unit initiated this procurement?")
3. **Inappropriate responses**: Mark as inappropriate if answer contains "I don't know", "not sure", "can't remember", or is completely unrelated to the question
4. **Field mapping**: Map the answer to the field that best matches the question being asked
5. **Confidence scoring**: High confidence if answer directly addresses the question, low if unclear

**Examples:**
- Question: "Which unit initiated this procurement?" + Answer: "Signals" → initiating_unit, appropriate, high confidence
- Question: "What is the item name?" + Answer: "Radio sets" → item_name, appropriate, high confidence  
- Question: "Which unit initiated this procurement?" + Answer: "I don't know" → inappropriate, low confidence

**Output Format:**
Return JSON with:
- field: the field name this answer maps to (must be one of the available fields)
- is_appropriate: true/false
- confidence: number between 0.0 and 1.0
- reason: brief explanation focusing on question-answer relationship
 
Example: {{\"field\": \"initiating_unit\", \"is_appropriate\": true, \"confidence\": 0.9, \"reason\": \"User answered the question about initiating unit with 'Signals'\"}}"""

    try:
        parser = JsonOutputParser()
        prompt_template = ChatPromptTemplate.from_messages([
            ("system", prompt),
            ("human", "Analyze this answer: {answer}")
        ])
        chain = prompt_template | llm | parser
        result = chain.invoke({"answer": answer_text})
        
        print(f"DEBUG CLASSIFICATION: LLM result={result}")
        
        # Validate the result
        if isinstance(result, dict):
            field = result.get("field", "")
            if field in candidate_fields:
                return {
                    "field": field,
                    "is_appropriate": result.get("is_appropriate", True),
                    "confidence": result.get("confidence", 0.5),
                    "reason": result.get("reason", "LLM classification")
                }
        
        # Fallback if LLM response is invalid
        return {
            "field": candidate_fields[0] if candidate_fields else "",
            "is_appropriate": False,
            "confidence": 0.0,
            "reason": "Invalid LLM response"
        }
        
    except Exception as e:
        print(f"Error in LLM classification: {e}")
        # Final fallback
        return {
            "field": candidate_fields[0] if candidate_fields else "",
            "is_appropriate": True,  # Assume appropriate if we can't determine
            "confidence": 0.3,
            "reason": "Fallback due to error"
        }


def generate_session_id() -> str:
    """Generate a unique session ID."""
    return str(uuid.uuid4())


def get_session(session_id: str) -> Optional[AgentState]:
    """Get session state by ID."""
    session = SESSIONS.get(session_id)
    print(f"GET SESSION: {session_id} -> {session is not None}")
    if session:
        print(f"Session data: missing_fields={session.get('missing_fields')}, questions={session.get('questions_for_user')}")
    return session


def save_session(session_id: str, state: AgentState) -> None:
    """Save session state."""
    SESSIONS[session_id] = state
    print(f"SAVE SESSION: {session_id} -> missing_fields={state.get('missing_fields')}, questions={state.get('questions_for_user')}")


def clear_session(session_id: str) -> None:
    """Clear session state."""
    if session_id in SESSIONS:
        del SESSIONS[session_id]
