"""Wiring.

    researcher -> counsel -> opposing_counsel -> verifier -> finalize -> END
        ^                                            |
        +------------------ retry -------------------+
"""

from collections.abc import Callable
from functools import lru_cache

from langgraph.graph import END, START, StateGraph

from src.agents import nodes
from src.agents.state import BriefState
from src.config import settings
from src.retrieval.titles import title_of
from src.verifier.grounding import grounding_rate


@lru_cache(maxsize=1)
def build_graph():
    g = StateGraph(BriefState)
    g.add_node("researcher", nodes.researcher)
    g.add_node("counsel", nodes.counsel)
    g.add_node("opposing_counsel", nodes.opposing_counsel)
    g.add_node("verifier", nodes.verifier)
    g.add_node("finalize", nodes.finalize)

    g.add_edge(START, "researcher")
    g.add_edge("researcher", "counsel")
    g.add_edge("counsel", "opposing_counsel")
    g.add_edge("opposing_counsel", "verifier")
    g.add_conditional_edges(
        "verifier", nodes.route_after_verifier, {"retry": "researcher", "finalize": "finalize"}
    )
    g.add_edge("finalize", END)
    return g.compile()


def run_brief(
    case_facts: str,
    issues: list[str],
    side: str = "petitioner",
    position: str = "",
    on_event: Callable[[dict], None] | None = None,
) -> dict:
    """Run the agents and return the finished brief. on_event gets live progress."""
    state: BriefState = {
        "case_facts": case_facts, "issues": issues, "side": side, "position": position,
        "support_query": "", "counter_query": "",
        "retrieved": [], "support_ids": [], "counter_ids": [], "counter_seen": [],
        "arguments": [], "rebuttals": [], "verdicts": [], "unresolved": [],
        "retry_count": 0, "max_retries": settings.max_retries, "trace": [],
    }
    # Our own retry limit should always stop the loop first. This is the backstop:
    # 4 nodes per pass, plus finalize, plus a little slack.
    limit = 4 * (settings.max_retries + 1) + 5

    seen = 0
    for state in build_graph().stream(state, {"recursion_limit": limit}, stream_mode="values"):
        for event in state["trace"][seen:]:
            if on_event:
                on_event(event)
        seen = len(state["trace"])
    return to_brief(state)


def to_brief(state: BriefState) -> dict:
    """Final state -> the JSON the UI renders. Claims carry their own verdicts."""
    verdicts = {v["arg_id"]: v for v in state["verdicts"]}

    def claim(arg):
        v = verdicts[arg["arg_id"]]
        return {
            **arg,
            "grounded": v["grounded"],
            "reason": v["reason"],
            "citations": [{**c, "span": s} for c, s in zip(arg["citations"], v["spans"])],
        }

    cited = {c["chunk_id"] for a in state["arguments"] + state["rebuttals"] for c in a["citations"]}
    return {
        "side": state["side"],
        "position": state["position"],
        "arguments": [claim(a) for a in state["arguments"]],
        "rebuttals": [claim(r) for r in state["rebuttals"]],
        "unresolved": state["unresolved"],
        "sources": {
            c["chunk_id"]: {"title": title_of(c["source"]), "text": c["text"]}
            for c in state["retrieved"] if c["chunk_id"] in cited
        },
        "grounding_rate": grounding_rate(state["verdicts"]),
        "passes": state["retry_count"] + 1,
        # Cached replies still count here, so this is what a fresh run would cost.
        "cost_usd": sum(e["cost_usd"] for e in state["trace"]),
        "trace": state["trace"],
    }
