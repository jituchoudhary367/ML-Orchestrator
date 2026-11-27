"""
Planner Agent (Stage 2)
- Receives dataset_path + objective
- Detects problem type (classification / regression / timeseries)
- Generates ordered execution plan
- Uses LLM if available, falls back to keyword heuristics
"""
import logging

from app.llm.client import get_llm_client, wrap_untrusted_data
from app.llm.prompts.planner import PLANNER_SYSTEM_PROMPT
from app.orchestrator.state import MLState

logger = logging.getLogger(__name__)

CLASSIFICATION_KEYWORDS = [
    "churn", "fraud", "default", "approve", "reject", "classify",
    "classification", "predict whether", "will the customer", "is the",
    "spam", "sentiment", "detect", "diagnosis", "cancer", "disease",
]
REGRESSION_KEYWORDS = [
    "price", "revenue", "sales", "income", "profit", "cost", "salary",
    "regression", "how much", "forecast revenue", "estimate", "demand",
]
TIMESERIES_KEYWORDS = [
    "time series", "next month", "next quarter", "next week", "future",
    "forecast sales", "temporal", "sequence", "over time", "trend",
]

PIPELINE_STAGES = [
    "data_analysis",
    "data_cleaning",
    "feature_engineering",
    "model_selection",
    "training",
    "evaluation",
    "deployment",
    "monitoring",
]


class PlannerAgent:
    """
    Planner Agent — converts objective into problem type + execution plan.

    Tools:
    - detect_problem_type: keyword + LLM analysis
    - generate_execution_plan: returns ordered stage list
    """

    name = "planner"

    def run(self, state: MLState) -> MLState:
        logger.info("[PlannerAgent] Analyzing objective and planning pipeline...")
        objective = state.objective
        llm_client = get_llm_client(state.user_id)

        # Try LLM first; fall back to keyword heuristics
        problem_type = self._detect_with_llm(objective, llm_client)
        llm_used = bool(problem_type) and llm_client.call_count > 0
        if not problem_type:
            problem_type = self._detect_with_keywords(objective)

        execution_plan = self._generate_execution_plan(problem_type, state.retrain_from_stage)

        state.problem_type = problem_type
        state.execution_plan = execution_plan
        state.agent_outputs[self.name] = {
            "objective": objective,
            "problem_type": problem_type,
            "execution_plan": execution_plan,
            "llm_used": llm_used,
        }

        logger.info(f"[PlannerAgent] Problem type: {problem_type} | Plan: {execution_plan}")
        return state

    def _detect_with_llm(self, objective: str, llm_client) -> str | None:
        if not llm_client.available:
            return None
        result = llm_client.complete_json(
            system_prompt=PLANNER_SYSTEM_PROMPT,
            user_message=wrap_untrusted_data("user_objective", objective, max_len=2000),
        )
        if result and "problem_type" in result:
            pt = result["problem_type"].lower()
            if pt in ("classification", "regression", "timeseries"):
                return pt
        return None

    def _detect_with_keywords(self, objective: str) -> str:
        obj_lower = objective.lower()
        for kw in TIMESERIES_KEYWORDS:
            if kw in obj_lower:
                return "timeseries"
        for kw in REGRESSION_KEYWORDS:
            if kw in obj_lower:
                return "regression"
        return "classification"   # safe default

    def _generate_execution_plan(
        self, problem_type: str, retrain_from_stage: str | None
    ) -> list[str]:
        plan = list(PIPELINE_STAGES)
        # Time series: note as partially supported (regression models still apply)
        if problem_type == "timeseries":
            logger.info(
                "Time series detected. MVP uses regression models as approximation. "
                "Dedicated LSTM/Prophet support is a roadmap item."
            )
        return plan