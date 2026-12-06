# PipingFlow Evaluation Report

- **Tasks loaded:** 25
- **Scored responses:** 65
- **Majority-Prior Baseline:** 40.0%

## Model x Condition Accuracy

| Model :: Condition | N | Correct | Accuracy | Errors (decoy / off_by_1 / wrong / unparsed) |
| --- | ---: | ---: | ---: | --- |
| `google:gemini-3.5-flash-lite::C0` | 20 | 4 | 20.0% | 7 / 0 / 9 / 0 |
| `google:gemini-3.5-flash-lite::C1` | 25 | 9 | 36.0% | 4 / 1 / 11 / 0 |
| `google:gemini-3.5-flash-lite::C3` | 20 | 14 | 70.0% | 1 / 2 / 3 / 0 |

## Causal Perception vs Reasoning & Counterfactual Twins

| Model | C0 Blind | C1 Visual | C3 Oracle | Gain (C1-C0) | Perception Gap (C3-C1) | Twin Pair Acc | Collapse | Nuisance Flip |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `google:gemini-3.5-flash-lite` | 20.0% | 40.0% | 70.0% | 20.0% | 30.0% | 10.0% | 20.0% | 40.0% |
