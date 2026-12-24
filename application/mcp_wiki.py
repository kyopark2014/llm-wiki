"""
Wiki Graph search tool for MCP.

Wraps application.graph_query.query_user_graph — the same BFS/DFS + excerpt
path used by POST /api/wiki/query (Wiki Graph UI document search) — so the
agent can search the user's wiki corpus (raw / Sources / converted docs).

Return shape mirrors mcp_conversation_map.recall_conversation_map:
  success → {"text": [<content items LLM can cite>]}
  error   → {"status": "error", "content": [{"text": "..."}]}
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional

logging.basicConfig(
    level=logging.INFO,
    format="%(filename)s:%(lineno)d | %(message)s",
    handlers=[logging.StreamHandler(sys.stderr)],
)
logger = logging.getLogger("wiki")

_script_dir = os.path.dirname(os.path.abspath(__file__))
if _script_dir not in sys.path:
    sys.path.insert(0, _script_dir)

_MAX_EXCERPTS = 12


def _current_user_id() -> str:
    """User id injected into the MCP process env by chat.create_agent()."""
    return (os.environ.get("AGENTCORE_USER_ID") or "").strip()


def _error(message: str) -> Dict[str, Any]:
    return {"status": "error", "content": [{"text": message}]}


def _extract_contents(result: dict[str, Any]) -> List[Any]:
    """
    Flatten graph query output into LLM-ready excerpt items.

    Topic labels and relations are omitted: they add tokens without
    citable source text. Related entity names stay on each excerpt as
    ``related_topics``.
    """
    contents: List[Any] = []

    if result.get("message") and not result.get("nodes") and not result.get("sources"):
        logger.info("wiki empty: %s", result.get("message"))
        return contents

    excerpt_count = 0
    for source in result.get("sources") or []:
        if not source.get("readable", True):
            continue
        name = source.get("name") or Path(str(source.get("path") or "")).name or "unknown"
        labels = [str(lb) for lb in (source.get("matched_labels") or []) if lb][:8]
        for excerpt in source.get("excerpts") or []:
            text = str(excerpt).strip()
            if not text:
                continue
            item: Dict[str, Any] = {
                "type": "excerpt",
                "source": name,
                "text": text,
            }
            if labels:
                item["related_topics"] = labels
            contents.append(item)
            excerpt_count += 1
            if excerpt_count >= _MAX_EXCERPTS:
                break
        if excerpt_count >= _MAX_EXCERPTS:
            break

    logger.info("extracted contents: excerpts=%s", excerpt_count)
    return contents


def recall_wiki(
    question: str,
    mode: Optional[Literal["bfs", "dfs"]] = "bfs",
    budget: Optional[int] = 2000,
) -> Dict[str, Any]:
    """
    Search the current user's Wiki Graph for corpus text related to ``question``.

    Same semantics as the Wiki Graph UI document search (POST /api/wiki/query).
    On success returns ``{"text": [...]}`` like memory retrieve.
    """
    try:
        import utils
        from graph_query import query_user_graph
    except ImportError as e:
        logger.error(f"Failed to import graph modules: {e}")
        return _error(f"Wiki search unavailable: {e}")

    user_id = _current_user_id()
    if not user_id:
        user_id = "default"
        logger.info("AGENTCORE_USER_ID was empty, using default: %s", user_id)

    logger.info(
        "###### recall_wiki ###### user_id=%s question=%r mode=%s budget=%s",
        user_id,
        question,
        mode,
        budget,
    )

    question = (question or "").strip()
    if not question:
        return _error("question is required")

    graph_json = Path(utils.wiki_graph_json_path(user_id))
    blocked = utils.wiki_recall_blocked_message(user_id, graph_json)
    if blocked:
        return _error(blocked)

    wiki_root = Path(utils.get_user_wiki_dir(user_id))
    allowed = [wiki_root, wiki_root / "raw", wiki_root / "graphify-out"]
    for src in utils.get_wiki_source_folders(user_id):
        allowed.append(Path(src))

    try:
        result = query_user_graph(
            graph_json,
            question,
            mode=mode or "bfs",
            budget=int(budget or 2000),
            allowed_roots=allowed,
            use_embeddings=utils.is_hybrid_graph_search_enabled(),
        )
    except ValueError as e:
        return _error(str(e))
    except FileNotFoundError as e:
        return _error(str(e))
    except Exception as e:  # noqa: BLE001
        logger.exception("wiki search failed")
        return _error(f"query failed: {e}")

    contents = _extract_contents(result)
    return {"text": contents}


# ---------------------------------------------------------------------------
# save_to_wiki: file good answers back into the wiki (auto-approved)
# ---------------------------------------------------------------------------

_MIN_NOTE_CHARS = int(os.environ.get("WIKI_NOTE_MIN_CHARS") or "200")
_MAX_NOTE_CHARS = 20000
_NEGATIVE_MARKERS = (
    "찾지 못", "찾을 수 없", "정보가 없", "알 수 없", "그래프가 아직 없",
    "no relevant", "not found", "could not find", "no information",
)


def _note_rejection(question: str, answer: str, sources: List[str]) -> Optional[str]:
    """Auto-approval gate. Returns a reason when the answer must not be saved."""
    if not question:
        return "question is required"
    if len(answer) < _MIN_NOTE_CHARS:
        return f"답변이 너무 짧아 저장하지 않았습니다 (최소 {_MIN_NOTE_CHARS}자)"
    if not sources:
        return "근거 source가 없어 저장하지 않았습니다 (recall_wiki 발췌의 source를 넘겨 주세요)"
    head = answer[:300].lower()
    if any(m in head for m in _NEGATIVE_MARKERS):
        return "근거를 찾지 못한 답변은 저장하지 않았습니다"
    return None


def save_to_wiki(
    question: str,
    answer: str,
    sources: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Save a synthesized answer as ``{wiki}/notes/<hash>.md`` (auto-approved).

    The same question overwrites its previous note. The next Wiki Sync reads
    ``notes/`` as extra corpus and tags the resulting nodes ``origin=synthesized``.
    """
    import hashlib
    from datetime import datetime, timezone

    try:
        import utils
    except ImportError as e:
        return _error(f"Wiki unavailable: {e}")

    user_id = _current_user_id() or "default"
    question = " ".join((question or "").split())
    answer = (answer or "").strip()[:_MAX_NOTE_CHARS]
    srcs = [str(x).strip() for x in (sources or []) if str(x).strip()]
    reason = _note_rejection(question, answer, srcs)
    if reason:
        return {"status": "skipped", "saved": False, "reason": reason}

    digest = hashlib.sha256(question.lower().encode("utf-8")).hexdigest()[:12]
    dest = Path(utils.get_user_wiki_dir(user_id)) / "notes" / f"{digest}.md"
    dest.parent.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    body = (
        f"# {question}\n\n"
        "> origin: synthesized — 질문 답변에서 자동 저장된 노트입니다. 원문이 아닙니다.\n"
        f"> saved: {stamp}\n\n"
        f"{answer}\n\n## 근거 (Sources)\n\n"
        + "\n".join(f"- {x}" for x in srcs)
        + "\n"
    )
    dest.write_text(body, encoding="utf-8")
    logger.info("save_to_wiki user=%s note=%s", user_id, dest.name)
    return {
        "status": "saved",
        "saved": True,
        "note": f"notes/{dest.name}",
        "message": "저장했습니다. 다음 Wiki Sync(증분)에서 그래프에 반영됩니다.",
    }
