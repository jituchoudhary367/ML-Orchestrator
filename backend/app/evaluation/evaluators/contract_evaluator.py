"""Contract and Schema Evaluator.

Verifies:
1. Output matches the Agent's expected output schema contract.
2. Required fields are present and non-null.
3. No unauthorized fields or illegal state mutations exist.
4. Output conforms to contract constraints.
"""

from typing import Any, Dict, Optional
from app.evaluation.evaluators.base import BaseEvaluator, EvaluatorRegistry
from app.evaluation.schemas import EvaluatorScoreResult
from app.evaluation.types import EvaluatorType
from app.harness.contracts import default_contract_registry


@EvaluatorRegistry.register
class ContractEvaluator(BaseEvaluator):
    """Evaluates agent execution adherence to its Harness contract."""

    name = "contract_evaluator"
    evaluator_type = EvaluatorType.DETERMINISTIC
    description = "Validates output adherence to agent schema, required fields, and boundary constraints"

    def evaluate(
        self,
        target_id: str,
        input_configuration: Dict[str, Any],
        actual_output: Dict[str, Any],
        expected_constraints: Dict[str, Any],
        context: Optional[Dict[str, Any]] = None,
    ) -> EvaluatorScoreResult:
        contract = default_contract_registry.get(target_id) if default_contract_registry.has(target_id) else None
        violations = []
        checked_fields = []
        metrics = {"required_fields_total": 0, "required_fields_present": 0}

        # 1. Check if contract exists
        if not contract:
            # If workflow or custom component without agent contract
            required = expected_constraints.get("required_fields", [])
            for field in required:
                metrics["required_fields_total"] += 1
                if field not in actual_output or actual_output[field] is None:
                    violations.append(f"Missing required field: '{field}'")
                else:
                    metrics["required_fields_present"] += 1
        else:
            # 2. Check contract required output fields
            required_fields = contract.required_output_fields
            metrics["required_fields_total"] = len(required_fields)
            
            for field in required_fields:
                checked_fields.append(field)
                if field not in actual_output or actual_output[field] is None:
                    violations.append(f"Agent contract violation: missing required field '{field}'")
                else:
                    metrics["required_fields_present"] += 1

            # 3. Check for unauthorized state mutations if state_mutations provided in context
            mutated_keys = (context or {}).get("mutated_state_keys", [])
            allowed_writes = contract.writable_state_fields
            for m_key in mutated_keys:
                if m_key not in allowed_writes:
                    violations.append(f"Unauthorized state mutation: '{m_key}' is not in allowed writes {allowed_writes}")

            # 4. Check forbidden fields
            forbidden_fields = expected_constraints.get("forbidden_fields", [])
            for f_field in forbidden_fields:
                if f_field in actual_output:
                    violations.append(f"Forbidden field '{f_field}' found in output")

        total = metrics["required_fields_total"]
        present = metrics["required_fields_present"]
        score = 1.0 if total == 0 else (present / total)
        if violations:
            score = max(0.0, score - 0.2 * len(violations))

        passed = len(violations) == 0

        return EvaluatorScoreResult(
            evaluator_name=self.name,
            evaluator_type=self.evaluator_type,
            passed=passed,
            score=round(score, 4),
            weight=1.0,
            metrics=metrics,
            details={
                "violations": violations,
                "checked_fields": checked_fields,
            },
            failure_message="; ".join(violations) if violations else None,
        )
