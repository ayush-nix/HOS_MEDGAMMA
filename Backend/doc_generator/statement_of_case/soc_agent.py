"""SOC Conversation Agent - Wrapper for LangGraph workflow."""
from typing import Dict, Any

from schemas.soc import AgentState, StatementOfCase
from statement_of_case.soc import (
    extraction_node,
    question_generation_node,
    justification_generation_node,
    should_ask_user,
    classify_answer_to_field,
    get_session,
    save_session,
    clear_session,
)


class SOCAgent:
    """Agent class for managing SOC conversation workflow."""
    
    def process(
        self, 
        session_id: str, 
        user_prompt: str, 
        doc_content: str = ""
    ) -> Dict[str, Any]:
        """
        Process a conversation turn for SoC generation.
        
        Args:
            session_id: Session identifier
            user_prompt: User's input text
            doc_content: Extracted document content
            
        Returns:
            Dictionary with status and response data
        """
        print(f"=== SOC CONVERSATION AGENT CALLED ===")
        print(f"Session ID: {session_id}")
        print(f"User Prompt: '{user_prompt}'")
        
        # Get existing session or create new one
        state = get_session(session_id)
        print(f"Existing session found: {state is not None}")
        
        if state is None:
            # Initialize new state
            state: AgentState = AgentState(
                user_prompt=user_prompt,
                doc_content=doc_content,
                extracted_data=StatementOfCase(),
                missing_fields=[],
                questions_for_user=[],
                final_output=None,
                conversation_history=[],
            )
            # Record the first user turn so logger Q&A includes initial input.
            conversation_history = state.get("conversation_history", [])
            conversation_history.append({
                "user_input": user_prompt,
            })
            state = {**state, "conversation_history": conversation_history}
        else:
            print(f"=== PROCESSING EXISTING SESSION ===")
            # Existing session - add user prompt to conversation history
            conversation_history = state.get("conversation_history", [])
            conversation_history.append({
                "user_input": user_prompt,
            })
            state = {**state, "conversation_history": conversation_history}
            print(f"Updated conversation history: {conversation_history}")

            # If there are pending questions, intelligently classify this user_prompt
            if state.get("missing_fields"):
                print(f"=== MISSING FIELDS FOUND - PROCESSING ANSWER ===")
                current_question = None
                conversation_history = state.get("conversation_history", [])
                
                # Look for the most recent system question in conversation history
                for entry in reversed(conversation_history):
                    if entry.get("system_response") and "?" in entry.get("system_response", ""):
                        current_question = entry.get("system_response")
                        break
                
                # Fallback to questions_for_user if no system question found
                if not current_question and state.get("questions_for_user"):
                    current_question = state["questions_for_user"][0]
                
                print(f"DEBUG: Current question being answered: {current_question}")
                print(f"DEBUG: Missing fields: {state.get('missing_fields')}")
                
                # Use intelligent classification
                classification = classify_answer_to_field(
                    user_prompt, 
                    state["missing_fields"], 
                    current_question,
                    conversation_history
                )
                
                print(f"DEBUG: Answer classification: {classification}")
                
                # Check if the answer is appropriate
                if not classification["is_appropriate"] or classification["confidence"] < 0.3:
                    # Answer is inappropriate or low confidence - ask for clarification
                    field_name = classification["field"].replace("_", " ")
                    clarification_message = (
                        f"I didn't quite understand your answer for {field_name}. "
                        f"{classification['reason']}. Could you please provide a clearer answer?"
                    )
                    
                    # Add clarification to conversation history
                    conversation_history = state.get("conversation_history", [])
                    conversation_history.append({
                        "system_response": clarification_message
                    })
                    
                    state = {
                        **state,
                        "conversation_history": conversation_history,
                        "questions_for_user": [clarification_message]
                    }
                    
                    save_session(session_id, state)
                    return {
                        "status": "needs_input",
                        "missing_fields": state["missing_fields"],
                        "questions_for_user": [clarification_message],
                    }
                
                # Answer is appropriate - update the field
                answered_field = classification["field"]
                updated_extracted = state["extracted_data"].copy(deep=True)
                setattr(updated_extracted, answered_field, user_prompt)

                remaining_missing = [f for f in state["missing_fields"] if f != answered_field]

                # User input was already recorded once at turn start; avoid duplicate entries.
                conversation_history = state.get("conversation_history", [])

                state = {
                    **state,
                    "extracted_data": updated_extracted,
                    "missing_fields": remaining_missing,
                    "conversation_history": conversation_history,
                    "questions_for_user": [],
                }

                # If more fields are missing, generate next questions and return immediately
                if remaining_missing:
                    state = question_generation_node(state)
                    save_session(session_id, state)
                    return {
                        "status": "needs_input",
                        "missing_fields": state["missing_fields"],
                        "questions_for_user": state["questions_for_user"],
                    }
                # Otherwise, all required inputs are present → proceed to final generation
                state = justification_generation_node(state)
                save_session(session_id, state)
                return {"status": "complete", "final_output": state["final_output"].model_dump()}
            else:
                print(f"=== NO MISSING FIELDS - PROCEEDING TO EXTRACTION ===")

        # Step 3: Extract info (this will analyze all information including conversation history)
        print(f"=== RUNNING EXTRACTION NODE ===")
        state = extraction_node(state)
        action = should_ask_user(state)
        print(f"=== EXTRACTION COMPLETE - ACTION: {action} ===")

        # Step 4: Ask user if fields missing
        if action == "ask_user":
            state = question_generation_node(state)
            save_session(session_id, state)
            return {
                "status": "needs_input",
                "missing_fields": state["missing_fields"],
                "questions_for_user": state["questions_for_user"],
            }
      
        # Step 5: Generate justification / final SoC
        state = justification_generation_node(state)
        save_session(session_id, state)
        return {"status": "complete", "final_output": state["final_output"].model_dump()}

