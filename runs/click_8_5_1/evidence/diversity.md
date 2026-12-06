# Measured Variation Report

5 packages, 10 pairs. Similarity = mean Jaccard overlap of changed symbols, coverage-selected regression tests, and spec terms (0 = nothing shared, 1 = identical). Near-duplicate threshold: 0.5.

| Task | Subsystem x Shape | Files changed | Symbols | P2P tests | Spec terms |
|---|---|---|---:|---:|---:|
| `click-port-range-type` | ParamType Parsing and Validation x - | __init__.py, types.py | 7 | 0 | 132 |
| `click-option-max-count` | Option Input Constraint and Precedence Policy x - | core.py | 6 | 0 | 3 |
| `click-group-fallback-command` | Command and Group Execution Lifecycle x - | core.py | 7 | 0 | 154 |
| `click-option-help-groups` | Help Formatting and Output Presentation x - | core.py, formatting.py | 9 | 0 | 146 |
| `click-result-json-helpers` | CliRunner Invocation and Result Inspection x - | testing.py | 5 | 0 | 121 |

| Pair | Symbols | P2P | Terms | Similarity |
|---|---:|---:|---:|---:|
| `click-option-max-count` / `click-option-help-groups` | 0.15 | 0.00 | 0.00 | **0.05** |
| `click-group-fallback-command` / `click-option-help-groups` | 0.00 | 0.00 | 0.13 | **0.04** |
| `click-option-help-groups` / `click-result-json-helpers` | 0.00 | 0.00 | 0.12 | **0.04** |
| `click-port-range-type` / `click-group-fallback-command` | 0.00 | 0.00 | 0.11 | **0.04** |
| `click-port-range-type` / `click-option-help-groups` | 0.00 | 0.00 | 0.09 | **0.03** |
| `click-group-fallback-command` / `click-result-json-helpers` | 0.00 | 0.00 | 0.09 | **0.03** |
| `click-port-range-type` / `click-result-json-helpers` | 0.00 | 0.00 | 0.09 | **0.03** |
| `click-option-max-count` / `click-group-fallback-command` | 0.00 | 0.00 | 0.00 | **0.00** |
| `click-option-max-count` / `click-result-json-helpers` | 0.00 | 0.00 | 0.00 | **0.00** |
| `click-port-range-type` / `click-option-max-count` | 0.00 | 0.00 | 0.00 | **0.00** |

Max similarity **0.0513**, mean **0.0260**; **0** pair(s) above threshold `0.5`.
