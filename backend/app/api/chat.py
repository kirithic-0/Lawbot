"""
Chat and Q&A Query API Router
"""

import json
import re
import asyncio
from typing import List, Optional, Tuple, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, status, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session
import httpx



def filter_and_reindex_citations(text: str, citations: List[dict]) -> Tuple[str, List[dict]]:
    """
    Parses LLM output for '[Source X]' references, filters the citations list to only those cited,
    and re-indexes the references sequentially in both text and the returned list.
    """
    # 1. Normalize common citation formats to standard [Source X]
    text = re.sub(r'\[[Ss]ource:\s*(\d+)\]', r'[Source \1]', text)
    text = re.sub(r'\([Ss]ource\s*(\d+)\)', r'[Source \1]', text)
    # Handle malformed citations where LLM appends extra info after the number,
    # e.g. [Source 11, Section 16] or [Source 2, pg 5]  →  [Source 11] / [Source 2]
    text = re.sub(r'\[[Ss]ource\s+(\d+)[^\]]+\]', r'[Source \1]', text)
    
    # 2. If the model used simple numeric citations like [1] instead of [Source 1], normalize them
    if not re.search(r'\[[Ss]ource\s+\d+\]', text) and citations:
        def replace_numeric_citations(match):
            num_str = match.group(1)
            try:
                num = int(num_str)
                if 1 <= num <= len(citations):
                    return f"[Source {num}]"
            except ValueError:
                pass
            return match.group(0)
        text = re.sub(r'\[(\d+)\]', replace_numeric_citations, text)

    pattern = r'\[[Ss]ource\s+(\d+)\]'
    matches = re.findall(pattern, text)
    
    if not matches:
        # Fallback: if the model did not output any citations in the text, return an empty list
        # of citations so we do not show unrelated sources on the UI.
        return text, []
        
    unique_indices = []
    seen = set()
    for m in matches:
        idx = int(m) - 1
        if 0 <= idx < len(citations):
            if idx not in seen:
                seen.add(idx)
                unique_indices.append(idx)
                
    if not unique_indices:
        return text, citations
        
    filtered_citations = [citations[idx] for idx in unique_indices]
    index_map = {old_idx: new_idx + 1 for new_idx, old_idx in enumerate(unique_indices)}
    
    def replace_match(match):
        old_num = int(match.group(1))
        old_idx = old_num - 1
        if old_idx in index_map:
            return f"[Source {index_map[old_idx]}]"
        return match.group(0)
        
    new_text = re.sub(pattern, replace_match, text)
    return new_text, filtered_citations


from app.core.database import get_db
from app.api.auth import get_current_user
from app.models.db_models import User, Chat, Message
from app.services.rag_service import LegalRAGService
from app.core.config import settings


# ---------------------------------------------------------------------------
# RAG tool definition — given to the LLM on Turn 1
# ---------------------------------------------------------------------------

SEARCH_TOOL = {
    "type": "function",
    "function": {
        "name": "search_legal_database",
        "description": (
            "Search the Indian Educational Law database for relevant acts, sections, and provisions. "
            "Call this tool whenever the user asks a legal or factual question about Indian educational "
            "law, student rights, teacher qualifications, school regulations, fees, expulsion, "
            "examinations, RTE Act, or any other Indian educational topic. "
            "Do NOT call this tool for greetings, thank-yous, or purely conversational messages."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": (
                        "A clear, standalone, descriptive search query for the legal database. "
                        "If the user's message is a follow-up, incorporate relevant context from "
                        "the conversation so the query is self-contained."
                    )
                }
            },
            "required": ["query"]
        }
    }
}


# ---------------------------------------------------------------------------
# LLM API caller
# ---------------------------------------------------------------------------

async def call_llm_api(
    messages: List[dict],
    temperature: float = 0.1,
    max_tokens: int = 1500,
    tools: Optional[List[dict]] = None,
    tool_choice: str = "auto"
) -> Dict[str, Any]:
    """
    Calls the configured LLM API (Groq or Ollama) based on settings.
    Returns the full response dict so callers can inspect finish_reason and tool_calls.
    """
    provider = settings.LLM_PROVIDER.lower()

    if provider == "groq":
        api_key = settings.GROQ_API_KEY
        if not api_key:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Groq API Key is not configured on the server. Please add 'GROQ_API_KEY=gsk_...' to your backend/.env file, or set LLM_PROVIDER=ollama."
            )
        url = "https://api.groq.com/openai/v1/chat/completions"
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        }

        # Check if the configured model is a local model tag, default to Groq's model if so
        model = settings.LLM_MODEL
        if not model or model == "llama3.1:8b" or ":" in model:
            model = "llama-3.3-70b-versatile"

        payload: dict = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = tool_choice
        timeout = 30.0

    elif provider == "ollama":
        url = f"{settings.OLLAMA_BASE_URL}/v1/chat/completions"
        headers = {
            "Content-Type": "application/json"
        }

        # Use configured LLM_MODEL, fallback to llama3.1:8b if none is set or if set to Groq's default
        model = settings.LLM_MODEL
        if not model or model == "llama-3.3-70b-versatile":
            model = "llama3.1:8b"

        payload = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = tool_choice
        # Local LLM generation can be slower, so we use a longer timeout (90.0 seconds)
        timeout = 90.0

    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported LLM provider: {settings.LLM_PROVIDER}. Supported providers are 'groq' and 'ollama'."
        )

    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(url, headers=headers, json=payload)

            if response.status_code != 200:
                error_detail = response.text
                try:
                    error_json = response.json()
                    error_detail = error_json.get("error", {}).get("message", response.text)
                except Exception:
                    pass
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail=f"{provider.capitalize()} LLM API Error: {error_detail}"
                )

            return response.json()

    except httpx.RequestError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Failed to communicate with {provider.capitalize()} LLM API: {str(exc)}"
        )


def extract_content(response_json: Dict[str, Any]) -> str:
    """Safely extracts the text content from a chat completion response."""
    return (response_json.get("choices", [{}])[0]
                         .get("message", {})
                         .get("content") or "")



router = APIRouter(prefix="/chats", tags=["Chat"])


class ChatCreate(BaseModel):
    title: str


class QueryRequest(BaseModel):
    query: str


class CitationSchema(BaseModel):
    act: str
    section: str
    chapter: str
    chapter_title: str
    page: int
    section_title: str
    text: str


class MessageResponse(BaseModel):
    id: int
    role: str
    content: str
    citations: Optional[List[CitationSchema]] = None
    created_at: str


class ChatResponse(BaseModel):
    id: int
    title: str
    created_at: str


@router.get("", response_model=List[ChatResponse])
def get_chats(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Retrieve all chats for the logged-in user."""
    chats = db.query(Chat).filter(Chat.user_id == current_user.id).order_by(Chat.created_at.desc()).all()
    return [
        {
            "id": chat.id,
            "title": chat.title,
            "created_at": chat.created_at.isoformat()
        }
        for chat in chats
    ]


@router.post("", response_model=ChatResponse)
def create_chat(chat_in: ChatCreate, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Create a new chat conversation thread."""
    chat = Chat(title=chat_in.title, user_id=current_user.id)
    db.add(chat)
    db.commit()
    db.refresh(chat)
    return {
        "id": chat.id,
        "title": chat.title,
        "created_at": chat.created_at.isoformat()
    }


@router.delete("/{chat_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_chat(chat_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Delete a chat conversation thread and all its messages."""
    chat = db.query(Chat).filter(Chat.id == chat_id, Chat.user_id == current_user.id).first()
    if not chat:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat not found")
        
    db.delete(chat)
    db.commit()
    return


@router.get("/{chat_id}/messages", response_model=List[MessageResponse])
def get_messages(chat_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Retrieve all messages in a specific chat conversation."""
    chat = db.query(Chat).filter(Chat.id == chat_id, Chat.user_id == current_user.id).first()
    if not chat:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat not found")
        
    messages = db.query(Message).filter(Message.chat_id == chat_id).order_by(Message.created_at.asc()).all()
    
    response = []
    for msg in messages:
        citations_list = None
        if msg.citations:
            try:
                citations_list = json.loads(msg.citations)
            except Exception:
                citations_list = None
                
        response.append({
            "id": msg.id,
            "role": msg.role,
            "content": msg.content,
            "citations": citations_list,
            "created_at": msg.created_at.isoformat()
        })
    return response


@router.post("/{chat_id}/query", response_model=MessageResponse)
async def query_chat(
    chat_id: int,
    query_in: QueryRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Tool-Calling RAG pipeline:
    - Turn 1: LLM receives the user query and a 'search_legal_database' tool.
              It either calls the tool (legal query) or responds directly (conversational).
    - If tool called: run RAG retrieval with the LLM-generated search query,
              inject results, then run Turn 2 to get the final cited answer.
    - If no tool call: return the Turn 1 response directly.
    """
    # Verify chat ownership
    chat = db.query(Chat).filter(Chat.id == chat_id, Chat.user_id == current_user.id).first()
    if not chat:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat not found")

    query_text = query_in.query
    provider = settings.LLM_PROVIDER.lower()

    # Fetch conversation history (limit to last 15 messages)
    history = (
        db.query(Message)
        .filter(Message.chat_id == chat_id)
        .order_by(Message.created_at.desc())
        .limit(15)
        .all()
    )
    history.reverse()  # sort chronologically ascending

    # Build history payload — only include role/content (no internal fields)
    history_payload = [{"role": msg.role, "content": msg.content} for msg in history]

    # System prompt for Turn 1 — no context yet, just identity + tool guidance
    system_prompt_turn1 = (
        "You are NyayaBot, a precise and helpful AI legal assistant specializing in Indian Educational Law.\n\n"
        "You have access to a tool called 'search_legal_database' that searches official Indian educational "
        "law documents (Bare Acts). Use it whenever the user asks a legal or factual question.\n\n"
        "For greetings, thank-yous, or purely conversational messages, respond warmly and helpfully "
        "without calling the tool. Introduce yourself and explain that you can answer questions about "
        "Indian Educational Law based on official Bare Acts."
    )

    messages_turn1 = (
        [{"role": "system", "content": system_prompt_turn1}]
        + history_payload
        + [{"role": "user", "content": query_text}]
    )

    # -----------------------------------------------------------------------
    # Turn 1: LLM decides whether to call the RAG tool
    # -----------------------------------------------------------------------
    try:
        turn1_response = await call_llm_api(
            messages=messages_turn1,
            temperature=0.1,
            max_tokens=200,   # small — just need a tool call decision or short conversational reply
            tools=[SEARCH_TOOL],
            tool_choice="auto"
        )
    except Exception as e:
        if isinstance(e, HTTPException):
            raise e
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error on Turn 1 LLM call: {str(e)}"
        )

    turn1_choice = turn1_response.get("choices", [{}])[0]
    finish_reason = turn1_choice.get("finish_reason", "stop")
    turn1_message = turn1_choice.get("message", {})
    tool_calls = turn1_message.get("tool_calls")

    # Save user message to DB
    user_msg = Message(chat_id=chat_id, role="user", content=query_text)
    db.add(user_msg)
    db.commit()

    # -----------------------------------------------------------------------
    # Path A: No tool call → conversational response, return directly
    # -----------------------------------------------------------------------
    if finish_reason != "tool_calls" or not tool_calls:
        assistant_content = turn1_message.get("content") or ""
        print(f"[Tool-Calling RAG] No tool call. Conversational response.")

        assistant_msg = Message(
            chat_id=chat_id,
            role="assistant",
            content=assistant_content,
            citations=json.dumps([])
        )
        db.add(assistant_msg)
        db.commit()
        db.refresh(assistant_msg)

        return {
            "id": assistant_msg.id,
            "role": assistant_msg.role,
            "content": assistant_msg.content,
            "citations": [],
            "created_at": assistant_msg.created_at.isoformat()
        }

    # -----------------------------------------------------------------------
    # Path B: Tool called → run RAG, then Turn 2
    # -----------------------------------------------------------------------
    # Extract the search query the LLM generated
    try:
        tool_call = tool_calls[0]
        tool_call_id = tool_call.get("id", "call_0")
        raw_args = tool_call.get("function", {}).get("arguments", "{}")
        search_query = json.loads(raw_args).get("query", query_text)
    except Exception:
        search_query = query_text
        tool_call_id = "call_0"

    print(f"\n[DEBUG RAG] Search Query: {search_query!r}")

    # Run RAG retrieval
    context_text = ""
    citations = []
    try:
        top_k_val = 8 if provider == "ollama" else 15
        embed_model = getattr(request.app.state, "embed_model", None)
        reranker = getattr(request.app.state, "reranker", None)

        context_text, citations = await asyncio.to_thread(
            LegalRAGService.retrieve_context_and_citations,
            search_query,
            embed_model,
            reranker,
            top_k=top_k_val
        )
        
        print(f"[DEBUG RAG] Retrieved {len(citations)} chunks.")
        for idx, c in enumerate(citations, 1):
            print(f"[DEBUG RAG] Source {idx}: {c['act']} - {c['section_title']} (score: {c.get('rerank_score', 'N/A')})")
            
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error in RAG retrieval service: {str(e)}"
        )

    # Build Turn 2 messages: original chain + assistant tool-call + tool result + citation system prompt
    system_prompt_turn2 = (
        "You are NyayaBot, a highly precise citation-focused AI legal assistant specializing in Indian Educational Law.\n\n"
        "Answer based ONLY on the facts in the CONTEXT provided by the search tool below. "
        "CRITICAL INSTRUCTION 1: Never invent exceptions or soften legal absolutes. If a law states a flat prohibition "
        "(e.g., 'No child shall be expelled'), state exactly that. Do not add caveats like 'without a valid reason' "
        "unless those exact words appear in the cited text.\n\n"
        "CRITICAL INSTRUCTION 2: Strict Entailment. DO NOT hallucinate facts or bridge gaps using outside knowledge. "
        "If the user asks about a specific condition (e.g. 'because of caste or religion') and the retrieved context "
        "does NOT explicitly mention those words or concepts, you MUST state that you cannot find the answer. "
        "Even if a section title sounds related (e.g. 'No denial of admission'), do NOT assert it applies to the "
        "user's specific condition unless the context text explicitly says so.\n\n"
        "If the context does not contain the answer or is not relevant, say "
        "'I cannot find the answer in the provided educational law context.'\n\n"
        "You MUST cite your source at the end of each sentence that relies on it using the EXACT source number "
        "from the CONTEXT block header, e.g. [Source 1] or [Source 2]. "
        "IMPORTANT: The Source number is the index in the CONTEXT list, NOT the legal section number. "
        "Do NOT write [Source 1, Section 16] or similar — write only [Source X] where X is the number "
        "shown in the 'Source [X]:' header of the CONTEXT entry you are drawing from.\n\n"
        "Provide clear, professional answers referencing the specific sections and chapters."
    )

    # Append the assistant's tool-call message (as returned by the LLM) and the tool result
    tool_result_content = context_text if context_text else "No relevant sections found in the database."

    messages_turn2 = (
        [{"role": "system", "content": system_prompt_turn2}]
        + history_payload
        + [{"role": "user", "content": query_text}]
        + [{"role": "assistant", "tool_calls": tool_calls}]
        + [{
            "role": "tool",
            "tool_call_id": tool_call_id,
            "content": tool_result_content
        }]
    )

    # -----------------------------------------------------------------------
    # Turn 2: LLM generates the final cited answer from the RAG context
    # -----------------------------------------------------------------------
    try:
        turn2_response = await call_llm_api(
            messages=messages_turn2,
            temperature=0.1,
            max_tokens=1500
            # No tools on Turn 2 — we only want a plain text answer
        )
        assistant_content = extract_content(turn2_response)
        print(f"\n[DEBUG LLM] Raw output:\n{assistant_content}\n")
        
        assistant_content, filtered_citations = filter_and_reindex_citations(assistant_content, citations)
        print(f"[DEBUG LLM] Filtered output citations count: {len(filtered_citations)}\n")

    except Exception as e:
        if isinstance(e, HTTPException):
            raise e
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error on Turn 2 LLM call: {str(e)}"
        )

    # Save assistant message to DB
    assistant_msg = Message(
        chat_id=chat_id,
        role="assistant",
        content=assistant_content,
        citations=json.dumps(filtered_citations)
    )
    db.add(assistant_msg)
    db.commit()
    db.refresh(assistant_msg)

    return {
        "id": assistant_msg.id,
        "role": assistant_msg.role,
        "content": assistant_msg.content,
        "citations": filtered_citations,
        "created_at": assistant_msg.created_at.isoformat()
    }
