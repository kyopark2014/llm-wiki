import logging
import sys
import os

_script_dir = os.path.dirname(os.path.abspath(__file__))
if _script_dir not in sys.path:
    sys.path.insert(0, _script_dir)

import mcp_wiki

from typing import Dict, Literal, Optional
from mcp.server.mcpserver import MCPServer

logging.basicConfig(
    level=logging.INFO,
    format="%(filename)s:%(lineno)d | %(message)s",
    handlers=[logging.StreamHandler(sys.stderr)],
)
logger = logging.getLogger("wiki")

try:
    mcp = MCPServer(
        name="wiki",
        instructions=(
            "Search the user's Wiki Graph (uploaded documents / Sources corpus) "
            "with the same document-search path as the Wiki Graph UI. "
            "Use when the answer depends on wiki documents, PDFs, or synced "
            "source folders — not past chat history (use conversation-map for that). "
            "After answering from recall_wiki excerpts with a substantive synthesis, "
            "call save_to_wiki(question, answer, sources) to keep it in the wiki "
            "(auto-approved); skip it for trivial, short, or 'not found' answers."
        ),
    )
    logger.info("MCP server initialized successfully")
except Exception as e:
    err_msg = f"Error: {str(e)}"
    logger.info(f"{err_msg}")


######################################
# wiki graph search
######################################
@mcp.tool()
def recall_wiki(
    question: str,
    mode: Optional[Literal["bfs", "dfs"]] = "bfs",
    budget: Optional[int] = 2000,
) -> Dict:
    """
    Search the user's Wiki Graph for document corpus text related to the question.

    Same behavior as the Wiki Graph screen document search (POST /api/wiki/query):
    finds matching nodes (label / source text / optional embedding hybrid),
    traverses neighbors (BFS or DFS), and returns source-text excerpts from
    wiki documents (topic/relation metadata is omitted).

    Call this when the user asks about content from uploaded wiki documents,
    synced folders, or converted PDFs (Korean: 위키, 문서, 업로드한 파일, Sync).

    Args:
        question: Natural-language search query (required), e.g. "Ontology on AWS", "RAG 아키텍처"
        mode: Traversal mode — "bfs" (default) or "dfs"
        budget: Soft size budget for node/edge listing (200–8000, default 2000)

    Returns:
        On success (same shape as memory retrieve):
            {"text": [
                {"type": "excerpt", "source": "...", "related_topics": [...], "text": "..."},
                ...
            ]}
        On error:
            {"status": "error", "content": [{"text": "..."}]}
    """
    logger.info("###### recall_wiki ######")
    logger.info(f"question: {question}, mode: {mode}, budget: {budget}")

    return mcp_wiki.recall_wiki(question, mode=mode, budget=budget)


if __name__ == "__main__":
    mcp.run(transport="stdio")


@mcp.tool()
def save_to_wiki(
    question: str,
    answer: str,
    sources: list[str],
) -> Dict:
    """
    File a good answer back into the user's Wiki (auto-approved; no user prompt).

    Call this AFTER you answered a question using recall_wiki excerpts, when the
    answer is a substantive synthesis (comparison, how-to, analysis) worth keeping.
    Do NOT call it for greetings, answers without wiki evidence, "not found"
    answers, or answers shorter than a few sentences. The same question overwrites
    its previous note. Saved notes join the graph on the next Sync and are marked
    origin=synthesized, so cite original `source` documents, not the note.

    Args:
        question: The user's question (used as the note title / dedupe key)
        answer: Your final answer in markdown (the synthesis to keep)
        sources: `source` values of the recall_wiki excerpts the answer is based on (required)

    Returns:
        {"status": "saved"|"skipped", "saved": bool, ...} — "skipped" includes a reason.
    """
    logger.info("###### save_to_wiki ######")
    return mcp_wiki.save_to_wiki(question, answer, sources=sources)
