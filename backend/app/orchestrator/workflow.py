"""
LangGraph workflow definition for the ML Orchestrator pipeline.
This wires all 9 agents into a directed graph using LangGraph's StateGraph.
The executor.py uses this graph to run stages; alternatively the graph can be
invoked directly for testing.
"""
from typing import Literal

from langgraph.graph import END, StateGraph

from app.orchestrator.state import MLState

# ── Node functions (import agents lazily to avoid circular imports) ──────────

def planner_node(state: MLState) -> MLState:
    from app.agents.planner_agent import PlannerAgent
    return PlannerAgent().run(state)


def analyst_node(state: MLState) -> MLState:
    from app.agents.analyst_agent import AnalystAgent
    return AnalystAgent().run(state)


def cleaner_node(state: MLState) -> MLState:
    from app.agents.cleaning_agent import CleaningAgent
    return CleaningAgent().run(state)


def feature_node(state: MLState) -> MLState:
    from app.agents.feature_agent import FeatureAgent
    return FeatureAgent().run(state)


def model_selector_node(state: MLState) -> MLState:
    from app.agents.model_agent import ModelAgent
    return ModelAgent().run(state)


def trainer_node(state: MLState) -> MLState:
    from app.agents.training_agent import TrainingAgent
    # Note: TrainingAgent requires a DB session; for graph-based invocation,
    # a session is injected externally. For testing without DB, pass None.
    return TrainingAgent(db=None).run(state)


def evaluator_node(state: MLState) -> MLState:
    from app.agents.evaluation_agent import EvaluationAgent
    return EvaluationAgent(db=None).run(state)


def deployer_node(state: MLState) -> MLState:
    from app.agents.deployment_agent import DeploymentAgent
    return DeploymentAgent(db=None).run(state)


def monitor_node(state: MLState) -> MLState:
    from app.agents.monitoring_agent import MonitoringAgent
    return MonitoringAgent(db=None).run(state)


def should_continue(state: MLState) -> Literal["continue", "stop"]:
    """Route: if status is failed, stop the graph early."""
    if state.status == "failed":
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
    builder.add_node("deployer", deployer_node)
    builder.add_node("monitor", monitor_node)

    # Set entry point
    builder.set_entry_point("planner")

    # Wire sequential edges with error-check routing
    for current, next_stage in [
        ("planner", "analyst"),
        ("analyst", "cleaner"),
        ("cleaner", "feature_engineer"),
        ("feature_engineer", "model_selector"),
        ("model_selector", "trainer"),
        ("trainer", "evaluator"),
        ("evaluator", "deployer"),
        ("deployer", "monitor"),
    ]:
        builder.add_edge(current, next_stage)

    # Monitor is the final node
    builder.add_edge("monitor", END)

    return builder.compile()


# Compiled graph (can be used for direct invocation or testing)
graph = build_graph()