# PipingFlow Evaluation Report

- **Tasks loaded:** 25
- **Scored responses:** 164
- **Majority-Prior Baseline:** 40.0%

## Model x Condition Accuracy

| Model :: Condition | N | Correct | Accuracy | Errors (decoy / off_by_1 / wrong / unparsed) |
| --- | ---: | ---: | ---: | --- |
| `google:gemini-3.5-flash-lite::C0` | 20 | 4 | 20.0% | 7 / 0 / 9 / 0 |
| `google:gemini-3.5-flash-lite::C1` | 25 | 9 | 36.0% | 4 / 1 / 11 / 0 |
| `google:gemini-3.5-flash-lite::C3` | 20 | 14 | 70.0% | 1 / 2 / 3 / 0 |
| `google:gemini-3.5-flash::C0` | 1 | 0 | 0.0% | 0 / 0 / 0 / 0 |
| `google:gemini-3.5-flash::C1` | 25 | 0 | 0.0% | 0 / 0 / 0 / 0 |
| `google:gemini-3.5-flash::C3` | 20 | 0 | 0.0% | 0 / 0 / 0 / 0 |
| `openrouter:nvidia/nemotron-3.5-super-vl:free::C0` | 20 | 7 | 35.0% | 2 / 0 / 10 / 1 |
| `openrouter:nvidia/nemotron-3.5-super-vl:free::C1` | 25 | 6 | 24.0% | 5 / 2 / 3 / 1 |
| `openrouter:nvidia/nemotron-3.5-super-vl:free::C3` | 8 | 0 | 0.0% | 0 / 0 / 0 / 0 |

## Causal Perception vs Reasoning & Counterfactual Twins

| Model | C0 Blind | C1 Visual | C3 Oracle | Gain (C1-C0) | Perception Gap (C3-C1) | Twin Pair Acc | Collapse | Nuisance Flip |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `google:gemini-3.5-flash` | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| `google:gemini-3.5-flash-lite` | 20.0% | 40.0% | 70.0% | 20.0% | 30.0% | 10.0% | 20.0% | 40.0% |
| `openrouter:nvidia/nemotron-3.5-super-vl:free` | 35.0% | 20.0% | 0.0% | -15.0% | -37.5% | 0.0% | 50.0% | 20.0% |
