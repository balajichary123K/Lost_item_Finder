"""LangGraph StateGraph orchestrating Intake -> Matcher -> Verifier (HITL) -> Recovery Coordinator."""

from __future__ import annotations

import logging
import uuid
from typing import Any

from app.agents.intake_agent import intake_agent_node
from app.agents.matcher_agent import matcher_agent_node
from app.agents.recovery_agent import recovery_coordinator_node
from app.agents.state import CampusLFState
from app.agents.verifier_agent import verifier_evaluate_node, verifier_generate_node

logger = logging.getLogger(__name__)


def _route_entry(state: CampusLFState) -> str:
    mode = state.get("mode", "match")
    if mode == "intake":
        return "intake"
    if mode == "verify_start":
        return "verifier_generate"
    if mode == "verify_submit":
        return "verifier_evaluate"
    return "matcher"


def _route_after_matcher(state: CampusLFState) -> str:
    # In standalone match mode, return candidates to UI so user chooses which match to verify.
    # If mode == "full_pipeline" and a high-confidence match exists, proceed directly to verifier.
    if state.get("mode") == "full_pipeline" and any(
        c.get("meets_threshold") for c in (state.get("match_candidates") or [])
    ):
        return "verifier_generate"
    return "__end__"


def _route_after_verify_eval(state: CampusLFState) -> str:
    if state.get("verification_passed"):
        return "recovery_coordinator"
    return "__end__"


def build_campus_lf_graph():
    """Compile the 4-agent LangGraph state machine with human-in-the-loop interruption."""
    from langgraph.checkpoint.memory import MemorySaver  # type: ignore
    from langgraph.graph import END, START, StateGraph  # type: ignore

    builder = StateGraph(CampusLFState)
    builder.add_node("intake", intake_agent_node)
    builder.add_node("matcher", matcher_agent_node)
    builder.add_node("verifier_generate", verifier_generate_node)
    builder.add_node("verifier_evaluate", verifier_evaluate_node)
    builder.add_node("recovery_coordinator", recovery_coordinator_node)

    builder.add_conditional_edges(
        START,
        _route_entry,
        {
            "intake": "intake",
            "matcher": "matcher",
            "verifier_generate": "verifier_generate",
            "verifier_evaluate": "verifier_evaluate",
        },
    )

    builder.add_edge("intake", END)
    builder.add_conditional_edges(
        "matcher",
        _route_after_matcher,
        {
            "verifier_generate": "verifier_generate",
            "__end__": END,
        },
    )
    # Human-in-the-loop: after generating targeted questions, pause before evaluation
    builder.add_edge("verifier_generate", "verifier_evaluate")
    builder.add_conditional_edges(
        "verifier_evaluate",
        _route_after_verify_eval,
        {
            "recovery_coordinator": "recovery_coordinator",
            "__end__": END,
        },
    )
    builder.add_edge("recovery_coordinator", END)

    checkpointer = MemorySaver()
    return builder.compile(
        checkpointer=checkpointer,
        interrupt_before=["verifier_evaluate"],
    )


_COMPILED_GRAPH = None


def get_graph():
    global _COMPILED_GRAPH
    if _COMPILED_GRAPH is None:
        _COMPILED_GRAPH = build_campus_lf_graph()
    return _COMPILED_GRAPH


def run_intake_workflow(payload: dict[str, Any]) -> CampusLFState:
    graph = get_graph()
    config = {"configurable": {"thread_id": f"intake_{uuid.uuid4().hex[:10]}"}}
    initial: CampusLFState = {
        "mode": "intake",
        "agent_trace": [],
        **payload,
    }
    return graph.invoke(initial, config=config)


def run_match_workflow(payload: dict[str, Any]) -> CampusLFState:
    graph = get_graph()
    config = {"configurable": {"thread_id": f"match_{uuid.uuid4().hex[:10]}"}}
    initial: CampusLFState = {
        "mode": "match",
        "agent_trace": [],
        **payload,
    }
    return graph.invoke(initial, config=config)


def run_verify_start_workflow(payload: dict[str, Any]) -> CampusLFState:
    """Invoke Intake/Matcher -> Verifier (generate questions) and pause via HITL interrupt."""
    graph = get_graph()
    session_id = payload.get("session_id") or f"ver_{uuid.uuid4().hex[:10]}"
    config = {"configurable": {"thread_id": session_id}}
    initial: CampusLFState = {
        "mode": "verify_start",
        "session_id": session_id,
        "langgraph_thread_id": session_id,
        "agent_trace": [],
        **payload,
    }
    return graph.invoke(initial, config=config)


def run_verify_submit_workflow(
    session_id: str,
    thread_id: str,
    answers: list[dict[str, str]],
) -> CampusLFState:
    """Resume the paused LangGraph thread with human answers -> Verifier Eval -> Recovery Coordinator."""
    graph = get_graph()
    config = {"configurable": {"thread_id": thread_id}}
    try:
        snapshot = graph.get_state(config)
        if snapshot and snapshot.next:
            graph.update_state(
                config,
                {"claimant_answers": answers},
                as_node="verifier_generate",
            )
            return graph.invoke(None, config=config)
    except Exception as exc:
        logger.info("Resuming verification via fresh evaluation entry (%s)", exc)

    # Fallback if server restarted and MemorySaver no longer holds the prior thread
    return graph.invoke(
        {
            "mode": "verify_submit",
            "session_id": session_id,
            "langgraph_thread_id": thread_id,
            "claimant_answers": answers,
            "agent_trace": ["[LangGraph] Restored verification thread from SQLite persistence."],
        },
        config={"configurable": {"thread_id": f"{thread_id}_resume"}},
    )
