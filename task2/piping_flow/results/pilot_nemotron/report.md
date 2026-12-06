# PipingFlow Evaluation Report

- **Tasks loaded:** 25
- **Scored responses:** 65
- **Majority-Prior Baseline:** 40.0%

## Model x Condition Accuracy

| Model :: Condition | N | Correct | Accuracy | Errors (decoy / off_by_1 / wrong / unparsed) |
| --- | ---: | ---: | ---: | --- |
| `openrouter:nvidia/nemotron-3.5-super-vl:free::C0` | 20 | 7 | 35.0% | 2 / 0 / 10 / 1 |
| `openrouter:nvidia/nemotron-3.5-super-vl:free::C1` | 25 | 6 | 24.0% | 5 / 2 / 3 / 1 |
| `openrouter:nvidia/nemotron-3.5-super-vl:free::C3` | 20 | 0 | 0.0% | 0 / 0 / 0 / 0 |

## Causal Perception vs Reasoning & Counterfactual Twins

| Model | C0 Blind | C1 Visual | C3 Oracle | Gain (C1-C0) | Perception Gap (C3-C1) | Twin Pair Acc | Collapse | Nuisance Flip |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `openrouter:nvidia/nemotron-3.5-super-vl:free` | 35.0% | 20.0% | 0.0% | -15.0% | -20.0% | 0.0% | 50.0% | 20.0% |
