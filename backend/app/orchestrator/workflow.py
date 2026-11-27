"""
LangGraph workflow definition for the ML Orchestrator pipeline.
Wires pipeline agents + reviewer gates into a StateGraph governed by AgentHarness.
"""
from typing import Callable, Literal

from langgraph.graph import END, StateGraph

from app.harness.engine import AgentHarness
from app.harness.types import ExecutionOutcome
from app.orchestrator.state import MLState


def _run_governed_node(
    agent_id: str,
    agent_fn: Callable[[MLState], MLState],
    state: MLState,
) -> MLState:
    """Execute a LangGraph node through the centralized AgentHarness."""
    if state.status in ("failed", "blocked", "cancelled"):
        return state
    harness = AgentHarness(
        db=None,
        workflow_id=state.workflow_id,
        trace_id=state.trace_id,
    )
    result = harness.execute_with_recovery(agent_id, agent_fn, state, emit_outbox=False)
    if not result.succeeded and result.outcome != ExecutionOutcome.BLOCKED:
        result.state.status = "failed"
    return result.state


# ── Node functions (import agents lazily to avoid circular imports) ──────────

def planner_node(state: MLState) -> MLState:
    from app.agents.planner_agent import PlannerAgent
    return _run_governed_node("planner", PlannerAgent().run, state)


def analyst_node(state: MLState) -> MLState:
    from app.agents.analyst_agent import AnalystAgent
    return _run_governed_node("analyst", AnalystAgent().run, state)


def cleaner_node(state: MLState) -> MLState:
    from app.agents.cleaning_agent import CleaningAgent
    return _run_governed_node("cleaner", CleaningAgent().run, state)


def feature_node(state: MLState) -> MLState:
    from app.agents.feature_agent import FeatureAgent
    return _run_governed_node("feature_engineer", FeatureAgent().run, state)


def model_selector_node(state: MLState) -> MLState:
    from app.agents.model_agent import ModelAgent
    return _run_governed_node("model_selector", ModelAgent().run, state)


def trainer_node(state: MLState) -> MLState:
    from app.agents.training_agent import TrainingAgent
    return _run_governed_node("trainer", TrainingAgent(db=None).run, state)


def evaluator_node(state: MLState) -> MLState:
    from app.agents.evaluation_agent import EvaluationAgent
    return _run_governed_node("evaluator", EvaluationAgent(db=None).run, state)


def reviewer_pre_node(state: MLState) -> MLState:
    from app.agents.reviewer_agent import ReviewerAgent
    return _run_governed_node("reviewer_pre", ReviewerAgent().run_pre_deploy, state)


def deployer_node(state: MLState) -> MLState:
    from app.agents.deployment_agent import DeploymentAgent
    return _run_governed_node("deployer", DeploymentAgent(db=None).run, state)


def reviewer_post_node(state: MLState) -> MLState:
    from app.agents.reviewer_agent import ReviewerAgent
    return _run_governed_node("reviewer_post", ReviewerAgent().run_post_deploy, state)


def monitor_node(state: MLState) -> MLState:
    from app.agents.monitoring_agent import MonitoringAgent
    return _run_governed_node("monitor", MonitoringAgent(db=None).run, state)


def should_continue(state: MLState) -> Literal["continue", "stop"]:
    """Route: if status is failed, blocked, or cancelled, stop the graph early."""
    if state.status in ("failed", "blocked", "cancelled"):
        return "stop"
    return "continue"


# ── Build the LangGraph StateGraph ───────────────────────────────────────────

def build_graph() -> StateGraph:
    builder = StateGraph(MLState)

    # Add all nodes
    builder.add_node("planner", planner_node)
    builder.add_node("analyst", analyst_node)
    builder.add_node("cleaner", cleaner_node)
    builder.add_node("feature_engineer", feature_node)
    builder.add_node("model_selector", model_selector_node)
    builder.add_node("trainer", trainer_node)
    builder.add_node("evaluator", evaluator_node)
    builder.add_node("reviewer_pre", reviewer_pre_node)
    builder.add_node("deployer", deployer_node)
    builder.add_node("reviewer_post", reviewer_post_node)
    builder.add_node("monitor", monitor_node)

    # Set entry point
    builder.set_entry_point("planner")

    # Wire sequential edges with failure/block routing
    transitions = [
        ("planner", "analyst"),
        ("analyst", "cleaner"),
        ("cleaner", "feature_engineer"),
        ("feature_engineer", "model_selector"),
        ("model_selector", "trainer"),
        ("trainer", "evaluator"),
        ("evaluator", "reviewer_pre"),
        ("reviewer_pre", "deployer"),
        ("deployer", "reviewer_post"),
        ("reviewer_post", "monitor"),
    ]
    for current, next_stage in transitions:
        builder.add_conditional_edges(
            current,
            should_continue,
            {"continue": next_stage, "stop": END},
        )

    # Monitor is the final node
    builder.add_edge("monitor", END)

    return builder.compile()


# Compiled graph (can be used for direct invocation or testing)
graph = build_graph()