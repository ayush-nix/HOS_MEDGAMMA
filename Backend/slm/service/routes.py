"""Plain `/slm/{type}/*` routes with direct DS calls."""
from __future__ import annotations

import importlib.util
import json
import logging
import uuid
from pathlib import Path
from threading import Lock
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from langchain_core.messages import AIMessage, HumanMessage

from . import chat_repo
from .auth import AuthUser, get_current_active_user
from .schemas import (
    HistoryResponse,
    NewChatResponse,
    QueryRequest,
    QueryResponseModel,
    RenameRequest,
    SimpleOk,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/slm", tags=["slm"])
_cache: dict[str, Any] = {}
_cache_lock = Lock()


def _resolve_slm_root(slm_type: str) -> Path:
    root = Path(__file__).resolve().parents[1] / slm_type
    ds_file = root / "ds.py"
    if not root.is_dir() or not ds_file.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Unknown SLM type: {slm_type}")
    return root


def _list_types() -> list[str]:
    slm_root = Path(__file__).resolve().parents[1]
    out: list[str] = []
    for p in slm_root.iterdir():
        if p.is_dir() and (p / "ds.py").is_file():
            out.append(p.name)
    return sorted(out)


def _get_dqs(slm_type: str):
    with _cache_lock:
        cached = _cache.get(slm_type)
        if cached is not None:
            return cached

        ds_root = _resolve_slm_root(slm_type)
        ds_path = ds_root / "ds.py"
        cfg_path = ds_root / "config.py"

        # Load each slm_type DS as an isolated module to avoid name collisions.
        unique_name = f"slm_{slm_type}_ds"
        spec = importlib.util.spec_from_file_location(unique_name, ds_path)
        if spec is None or spec.loader is None:
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, f"SLM '{slm_type}' failed to load")

        # Ensure `from config import Config` inside ds.py resolves to sibling config.py
        if cfg_path.is_file():
            cfg_spec = importlib.util.spec_from_file_location(f"slm_{slm_type}_config", cfg_path)
            if cfg_spec is not None and cfg_spec.loader is not None:
                cfg_module = importlib.util.module_from_spec(cfg_spec)
                cfg_spec.loader.exec_module(cfg_module)
                import sys
                sys.modules["config"] = cfg_module

        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)

        dqs = module.DocumentQuerySystem(persist_dir=str(ds_root / "db"), load_existing=True)
        _cache[slm_type] = dqs
        return dqs


def _build_history(provider_state: dict[str, Any] | None) -> list:
    out: list = []
    for m in (provider_state or {}).get("messages") or []:
        role = m.get("role")
        content = str(m.get("content", ""))
        if role == "user":
            out.append(HumanMessage(content=content))
        elif role == "assistant":
            out.append(AIMessage(content=content))
    return out


def _append_turn(provider_state: dict[str, Any] | None, prompt: str, answer: str) -> dict[str, Any]:
    prev = list((provider_state or {}).get("messages") or [])
    prev.append({"role": "user", "content": prompt})
    prev.append({"role": "assistant", "content": answer})
    return {"messages": prev}


@router.post("/{slm_type}/new_chat", response_model=NewChatResponse, status_code=status.HTTP_201_CREATED)
async def new_chat(
    slm_type: str,
    user: AuthUser = Depends(get_current_active_user),
):
    _resolve_slm_root(slm_type)
    chat_id = str(uuid.uuid4())
    await chat_repo.create_session(chat_id=chat_id, user_id=user.id, slm_type=slm_type)
    return NewChatResponse(chat_id=chat_id)


@router.post("/{slm_type}/query", response_model=QueryResponseModel)
async def query(
    slm_type: str,
    body: QueryRequest,
    user: AuthUser = Depends(get_current_active_user),
):
    dqs = _get_dqs(slm_type)
    doc = await chat_repo.assert_ownership(body.chat_id, user.id, slm_type)

    await chat_repo.append_message(
        body.chat_id,
        {"role": "user", "content": body.prompt},
        auto_title=not doc.get("messages"),
    )

    provider_state = doc.get("provider_state") or {}
    history = _build_history(provider_state)
    answer = await dqs.aask(body.prompt, chat_history=history)
    new_state = _append_turn(provider_state, body.prompt, answer)

    assistant_msg = {
        "role": "assistant",
        "content": answer,
        "meta": {},
    }
    await chat_repo.finalize_turn(
        body.chat_id,
        assistant_message=assistant_msg,
        provider_state=new_state,
    )

    return QueryResponseModel(
        answer=answer,
        chat_id=body.chat_id,
        meta={},
    )


@router.post("/{slm_type}/query/stream")
async def query_stream(
    slm_type: str,
    body: QueryRequest,
    user: AuthUser = Depends(get_current_active_user),
):
    dqs = _get_dqs(slm_type)
    doc = await chat_repo.assert_ownership(body.chat_id, user.id, slm_type)

    await chat_repo.append_message(
        body.chat_id,
        {"role": "user", "content": body.prompt},
        auto_title=not doc.get("messages"),
    )

    provider_state_in = doc.get("provider_state") or {}

    async def _bridge():
        final_answer = ""
        final_meta: dict = {}
        final_state: dict = provider_state_in
        try:
            history = _build_history(provider_state_in)
            final_answer = await dqs.aask(body.prompt, chat_history=history)
            final_state = _append_turn(provider_state_in, body.prompt, final_answer)
            yield f"data: {json.dumps({'token': final_answer})}\n\n"
            yield "event: done\ndata: " + json.dumps({
                "answer": final_answer,
                "meta": {},
                "provider_state": final_state,
            }) + "\n\n"
        except HTTPException:
            raise
        except Exception as e:
            logger.exception("Stream error for %s", slm_type)
            yield f"event: error\ndata: {json.dumps({'error': str(e)})}\n\n"
        finally:
            if final_answer:
                await chat_repo.finalize_turn(
                    body.chat_id,
                    assistant_message={
                        "role": "assistant",
                        "content": final_answer,
                        "meta": final_meta,
                    },
                    provider_state=final_state,
                )

    return StreamingResponse(
        _bridge(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )


@router.get("/{slm_type}/history", response_model=HistoryResponse)
async def history(
    slm_type: str,
    user: AuthUser = Depends(get_current_active_user),
):
    if slm_type not in _list_types():
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Unknown SLM type: {slm_type}")

    chats = await chat_repo.list_by_user_and_type(user.id, slm_type)
    return HistoryResponse(chats=chats)


@router.patch("/{slm_type}/rename", response_model=SimpleOk)
async def rename_chat(
    slm_type: str,
    body: RenameRequest,
    user: AuthUser = Depends(get_current_active_user),
):
    ok = await chat_repo.rename(body.chat_id, user.id, slm_type, body.name)
    if not ok:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Chat not found")
    return SimpleOk()


@router.delete("/{slm_type}/delete", response_model=SimpleOk)
async def delete_chat(
    slm_type: str,
    chat_id: str = Query(..., description="Chat ID to delete"),
    user: AuthUser = Depends(get_current_active_user),
):
    ok = await chat_repo.delete(chat_id, user.id, slm_type)
    if not ok:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Chat not found")
    return SimpleOk()
