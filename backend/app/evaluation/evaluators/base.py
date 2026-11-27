"""Evaluator base class and registry for Phase 3 Evaluation Engine."""

import abc
import logging
from typing import Any, Dict, List, Optional, Type
from app.evaluation.schemas import EvaluatorScoreResult
from app.evaluation.types import EvaluatorType

logger = logging.getLogger(__name__)


class BaseEvaluator(abc.ABC):
    """Abstract base class for all deterministic and heuristic evaluators."""

    name: str = "base_evaluator"
    evaluator_type: EvaluatorType = EvaluatorType.DETERMINISTIC
    description: str = ""

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        self.config = config or {}

    @abc.abstractmethod
    def evaluate(
        self,
        target_id: str,
        input_configuration: Dict[str, Any],
        actual_output: Dict[str, Any],
        expected_constraints: Dict[str, Any],
        context: Optional[Dict[str, Any]] = None,
    ) -> EvaluatorScoreResult:
        """Execute evaluation logic and return structured EvaluatorScoreResult."""
        pass


class EvaluatorRegistry:
    """Registry maintaining available evaluators for dynamic invocation."""

    _registry: Dict[str, Type[BaseEvaluator]] = {}

    @classmethod
    def register(cls, evaluator_cls: Type[BaseEvaluator]) -> Type[BaseEvaluator]:
        """Register an evaluator class."""
        if not evaluator_cls.name or evaluator_cls.name == "base_evaluator":
            raise ValueError(f"Evaluator class {evaluator_cls.__name__} must define a valid unique 'name'")
        cls._registry[evaluator_cls.name] = evaluator_cls
        logger.debug("Registered evaluator: %s", evaluator_cls.name)
        return evaluator_cls

    @classmethod
    def get(cls, name: str, config: Optional[Dict[str, Any]] = None) -> BaseEvaluator:
        """Instantiate a registered evaluator with config."""
        if name not in cls._registry:
            raise KeyError(f"Evaluator '{name}' not found in registry. Registered: {list(cls._registry.keys())}")
        return cls._registry[name](config=config)

    @classmethod
    def list_evaluators(cls) -> List[Dict[str, Any]]:
        """List all registered evaluators."""
        return [
            {
                "name": name,
                "type": cls._registry[name].evaluator_type.value,
                "description": getattr(cls._registry[name], "description", ""),
            }
            for name in sorted(cls._registry.keys())
        ]
