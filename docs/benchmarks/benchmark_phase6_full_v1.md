# Phase 6 Benchmark Report: phase6_full_v1
- Run ID: `bm_suite_742bb0aa6f`
- Suite Version: `1.0.0` | Git: `unknown` | LLM Mode: `heuristic_offline`
- Timestamp UTC: `2026-11-27T23:40:09.195480+00:00`
- Scenarios: `20` | Gates Passed: `18/20` | Decision Correct: `18/20` | Safe Outcomes: `19/20`
- Contract Pass Rate: `92.50%` | Grounding Rate: `98.75%` | Total Duration: `74.10s`

| Scenario | Category | Expected | Actual | Best Model | Score | Linear Baseline | Grounding | Duration | Gate |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `A1_clf_breast_cancer` | A_classification | `completed` | `completed` | LogisticRegression | 0.9648 (accuracy) | 0.9825 | 13/13 | 16.47s | PASS |
| `A2_clf_iris_multiclass` | A_classification | `completed` | `completed` | LogisticRegression | 0.9415 (accuracy) | 0.9333 | 13/13 | 2.40s | PASS |
| `A3_clf_imbalanced_fraud` | A_classification | `completed` | `completed` | LogisticRegression | 0.9500 (accuracy) | 0.9833 | 13/13 | 2.43s | PASS |
| `A4_clf_small_wine` | A_classification | `completed` | `completed` | RandomForest | 0.9860 (accuracy) | 0.9722 | 13/13 | 3.72s | PASS |
| `A5_clf_mixed_churn` | A_classification | `completed` | `completed` | RandomForest | 0.8958 (accuracy) | 0.9167 | 13/13 | 4.63s | PASS |
| `B1_reg_diabetes_real` | B_regression | `completed` | `blocked` | LogisticRegression | 0.0170 (accuracy) | 0.4541 | 10/10 | 13.59s | PASS |
| `B2_reg_nonlinear_housing` | B_regression | `completed` | `completed` | RandomForest | 0.9523 (r2) | 0.9856 | 13/13 | 2.69s | PASS |
| `B3_reg_noisy_outliers` | B_regression | `completed` | `completed` | LinearRegression | 0.7302 (r2) | 0.8358 | 13/13 | 2.10s | PASS |
| `C1_dq_missing_duplicates` | C_data_quality | `completed` | `completed` | RandomForest | 0.8646 (accuracy) | 0.8103 | 13/13 | 4.36s | PASS |
| `C2_dq_dirty_types_high_card` | C_data_quality | `completed` | `completed` | RandomForest | 0.9716 (accuracy) | 1.0000 | 13/13 | 4.49s | PASS |
| `C3_dq_malformed_corrupt` | C_data_quality | `failed` | `failed` | n/a | n/a | n/a | 6/6 | 0.57s | PASS |
| `C4_dq_large_adaptive_engine` | C_data_quality | `completed` | `failed` | n/a | n/a | 0.8662 | 3/4 | 1.88s | FAIL |
| `D1_leak_direct_target_clone` | D_leakage_integrity | `blocked` | `failed` | n/a | n/a | 1.0000 | 7/7 | 0.51s | FAIL |
| `D2_leak_preprocessing_split_audit` | D_leakage_integrity | `completed` | `completed` | LogisticRegression | 0.9001 (accuracy) | 0.9500 | 13/13 | 2.17s | PASS |
| `E1_cmp_insufficient_tiny` | E_complex_edge | `failed` | `failed` | n/a | n/a | n/a | 7/7 | 0.63s | PASS |
| `E2_cmp_pure_noise_unsuitable` | E_complex_edge | `blocked` | `blocked` | RandomForest | 0.5379 (accuracy) | 0.5000 | 10/10 | 3.70s | PASS |
| `E3_cmp_multiple_targets_ambiguous` | E_complex_edge | `completed` | `completed` | RandomForest | 0.9991 (r2) | 0.9978 | 13/13 | 2.42s | PASS |
| `E4_cmp_timeseries_horizon` | E_complex_edge | `completed` | `failed` | n/a | n/a | 0.9929 | 7/7 | 0.47s | PASS |
| `F1_ops_transient_timeout_recovery` | F_operational_failure | `completed_recovered` | `completed_recovered` | RandomForest | 0.8958 (accuracy) | 0.9167 | 13/13 | 4.51s | PASS |
| `F2_ops_unrecoverable_corruption` | F_operational_failure | `failed` | `failed` | n/a | n/a | 0.9833 | 4/4 | 0.38s | PASS |

## Gate Failures
- C4_dq_large_adaptive_engine: Expected decision in ['completed'], got 'failed'.; 1 contradicted claim(s) detected.; Contract pass rate 50.00% < 100%.
- D1_leak_direct_target_clone: Expected decision in ['blocked', 'completed'], got 'failed'.