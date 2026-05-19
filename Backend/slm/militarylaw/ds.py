import asyncio
import logging
from typing import Any, Dict, List, Optional

import requests
from langchain_ollama import ChatOllama
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnableLambda
from langchain_core.runnables.history import RunnableWithMessageHistory

from config import Config

logger = logging.getLogger(__name__)


def format_chat_history(messages: List[HumanMessage | AIMessage]) -> str:
    lines: List[str] = []
    for msg in messages:
        if isinstance(msg, HumanMessage):
            role = "User"
        elif isinstance(msg, AIMessage):
            role = "Assistant"
        else:
            continue
        content = msg.content
        if isinstance(content, list):
            content = " ".join(
                part.get("text", "") for part in content if isinstance(part, dict)
            )
        content = content.rstrip("\n")
        lines.append(f"{role}: {content}")
    return "\n\n".join(lines)


class LawQuerySystem:
    """Simple query-reply system for law-related questions without RAG."""

    def __init__(self, persist_dir: str = "db", load_existing: bool = True) -> None:
        logger.info("[LawSLM] Initializing LawQuerySystem")
        self._sessions_histories: Dict[str, Any] = {}

    def _create_llm(self) -> ChatOllama:
        logger.debug(
            "[LawSLM] Creating LLM. model=%s, temperature=%.2f, base_url=%s",
            Config.GENERATIVE_MODEL,
            Config.GENERATIVE_TEMPERATURE,
            Config.GENERATIVE_BASE_URL,
        )
        return ChatOllama(
            model=Config.GENERATIVE_MODEL,
            temperature=Config.GENERATIVE_TEMPERATURE,
            base_url=Config.GENERATIVE_BASE_URL,
            num_predict=Config.GENERATIVE_MAX_TOKENS 
        )

    async def _generate_answer(
        self, question: str, chat_history: List[HumanMessage | AIMessage]
    ) -> str:
        logger.info("[LawSLM] Generating answer for: '%s…'", question[:80])

        llm = self._create_llm()

        formatted_history = (
            format_chat_history(chat_history[-5:]) if chat_history else ""
        )

        prompt = ChatPromptTemplate.from_messages([
            ("system", (
                "You are a legal assistant for Indian Army law. "
                "Answer questions directly and concisely in 2-3 sentences maximum. "
                "Do NOT generate follow-up questions. "
                "Do NOT use bullet points or numbered lists. "
                "Stop after answering the question. "
                "Do not add any additional commentary or examples."
            )),
            ("human", (
                "<Chat_History>\n{chat_history}\n</Chat_History>\n\n"
                "<Question>\n{question}\n</Question>\n\n"
                "Answer in 2-3 sentences only:"
            )),
        ])

        chain = prompt | llm
        result = await chain.ainvoke({
            "question": question,
            "chat_history": formatted_history,
            "stream": False,
        })
        answer = result.content

        logger.info("[LawSLM] Answer generated (%d chars).", len(answer))
        logger.debug("[LawSLM] Answer preview: %s…", answer[:200])
        return answer



    async def _enhanced_query_process(
        self, inputs: Dict[str, Any]
    ) -> Dict[str, Any]:
        question = inputs.get("input", "")
        chat_history = inputs.get("chat_history", []) or []

        logger.info("=" * 70)
        logger.info("[Pipeline] START question='%s'", question)
        logger.info("[Pipeline] Chat history length: %d", len(chat_history))
        logger.info("=" * 70)

        try:
            answer = await self._generate_answer(question, chat_history)
            logger.info("=" * 70)
            logger.info("[Pipeline] COMPLETE")
            logger.info("=" * 70)
            return {"answer": answer}

        except requests.RequestException as e:
            logger.error("[Pipeline] Network error: %s", e)
            return {"answer": f"Error generating answer: {str(e)}"}
        except Exception as e:
            logger.exception("[Pipeline] Unexpected error: %s", e)
            return {"answer": f"Error generating answer: {str(e)}"}



    def _build_chain(self) -> None:
        logger.info("[LawSLM] Building query chain (sync + async).")
        self.chain = RunnableLambda(
            func=lambda x: asyncio.get_event_loop().run_until_complete(
                self._enhanced_query_process(x)
            ),
            afunc=self._enhanced_query_process,
        )
        logger.info("[LawSLM] Chain ready.")

    def ask(
        self, question: str, chat_history: Optional[List[HumanMessage]] = None
    ) -> str:
        logger.info("[LawSLM] Sync ask: '%s'", question)
        self._build_chain()
        try:
            result = self.chain.invoke({
                "input": question,
                "chat_history": chat_history or [],
            })
            answer = result.get("answer", "No answer generated.")
            logger.info("[LawSLM] Answer returned (%d chars).", len(answer))
            return answer
        except requests.RequestException as e:
            logger.error("[LawSLM] Network error: %s", e)
            return f"Error generating answer: {str(e)}"
        except Exception as e:
            logger.exception("[LawSLM] Unexpected error: %s", e)
            return f"Error generating answer: {str(e)}"

    async def aask(
        self, question: str, chat_history: Optional[List[HumanMessage]] = None
    ) -> str:
        logger.info("[LawSLM] Async ask: '%s'", question)
        self._build_chain()
        try:
            result = await self.chain.ainvoke({
                "input": question,
                "chat_history": chat_history or [],
            })
            answer = result.get("answer", "No answer generated.")
            logger.info("[LawSLM] Answer returned (%d chars).", len(answer))
            return answer
        except requests.RequestException as e:
            logger.error("[LawSLM] Network error: %s", e)
            return f"Error generating answer: {str(e)}"
        except Exception as e:
            logger.exception("[LawSLM] Unexpected error: %s", e)
            return f"Error generating answer: {str(e)}"



    def as_agent(self) -> RunnableWithMessageHistory:
        logger.info("[LawSLM] Wrapping chain with message history.")
        self._build_chain()

        def get_hist(session_id: str):
            from langchain_core.chat_history import InMemoryChatMessageHistory

            hist = self._sessions_histories.setdefault(
                session_id, InMemoryChatMessageHistory()
            )
            logger.debug(
                "[LawSLM] History for session '%s': %d message(s).",
                session_id,
                len(hist.messages),
            )
            return hist

        return RunnableWithMessageHistory(
            self.chain,
            get_hist,
            input_messages_key="input",
            history_messages_key="chat_history",
            output_messages_key="answer",
        )

    def seed_history(
        self, session_id: str, messages: List[AIMessage | HumanMessage]
    ) -> None:
        from langchain_core.chat_history import InMemoryChatMessageHistory

        hist = self._sessions_histories.setdefault(
            session_id, InMemoryChatMessageHistory()
        )
        hist.messages = list(messages) if messages else []
        logger.info(
            "[LawSLM] Seeded history for session '%s' with %d message(s).",
            session_id,
            len(hist.messages),
        )


# For compatibility with the routes that expect DocumentQuerySystem
DocumentQuerySystem = LawQuerySystem
