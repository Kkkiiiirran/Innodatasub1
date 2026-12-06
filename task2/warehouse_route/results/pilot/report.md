# WarehouseRoute Evaluation Report

- **Tasks loaded:** 25
- **Scored responses:** 65
- **Majority-Prior Baseline:** 40.0%

## Model x Condition Accuracy

| Model :: Condition | N | Correct | Accuracy | Errors (decoy / off_by_1 / wrong / unparsed) |
| --- | ---: | ---: | ---: | --- |
| `google:gemini-3.5-flash-lite::C0` | 20 | 7 | 35.0% | 3 / 0 / 7 / 0 |
| `google:gemini-3.5-flash-lite::C1` | 25 | 8 | 32.0% | 4 / 0 / 10 / 1 |
| `google:gemini-3.5-flash-lite::C3` | 20 | 9 | 45.0% | 4 / 0 / 6 / 0 |

## Causal Perception vs Reasoning & Counterfactual Twins

| Model | C0 Blind | C1 Visual | C3 Oracle | Gain (C1-C0) | Perception Gap (C3-C1) | Twin Pair Acc | Collapse | Nuisance Flip |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `google:gemini-3.5-flash-lite` | 35.0% | 25.0% | 45.0% | -10.0% | 20.0% | 0.0% | 60.0% | 60.0% |
