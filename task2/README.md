# Track 2 (Visual Task Factory) — Deep GitHub Research & Engineering Blueprint

This document breaks **Innodata AI Hackathon Track 2 (Visual Task Factory)** into **5 modular engineering parts**, analyzes relevant GitHub repositories for each part (both **direct Innodata Track 2 projects** and **broader open-source visual benchmark/synthesis/evaluation repos**), and maps out concrete techniques you can adapt using **free compute**: Kaggle / Colab T4 GPUs for open-weight Hugging Face models, plus free-quota access to *frontier* models (the brief requires frontier models, see **Model Access Plan** near the end).

---

## Official Brief (re-checked 6 Dec 2026)

**Sources:** the participant guide PDF, the event page at [hack2skill.com/event/innodata](https://hack2skill.com/event/innodata), the [Innodata event page](https://innodata.com/events/innodata-hackathon-2026/), and the Track 2 problem statement text pasted by the team.

**Problem statement (Track 2, "Visual Task Factory"):**

> Which visual capabilities matter most in real-world applications, and how can we reliably test whether frontier AI models possess them? Choose an image family and visual-understanding problem with meaningful practical impact. Build an automated pipeline that generates synthetic images, questions about those images, and verifiable reference answers. Explain the application your chosen problem supports, why errors matter, and how your synthetic examples represent its visual challenges. Teams choose their image family, application domain, and generation approach. Each task must require visual understanding, provide sufficient image evidence to answer the question, and include a reliable method for checking the answer. Explain how reference answers are established and validated independently of the model being evaluated. Use the generated tasks to evaluate frontier multimodal models and investigate their strengths and weaknesses.

**Checklist derived from the brief (every item needs a place in the write-up):**

1. Application and why errors matter (practical impact).
2. Why the synthetic images represent that application's visual challenges.
3. Each task requires vision (show a blind / text-only baseline fails).
4. Each image contains enough evidence to answer (readability and margin gates).
5. A reliable answer check, independent of the evaluated model (generator truth plus a pixel-only witness).
6. Evaluation of **frontier** multimodal models, not only small open models.
7. Strengths and weaknesses analysis (per skill, difficulty knob, and error type).

**Clarifications found while re-checking:**

- The image-generation method is the team's choice. Nothing requires a VLM to generate images; VLMs are the models under test.
- The participant guide PDF gives Track 2 only two bullet points and lists three unweighted criteria for both tracks. The five weighted Track 2 criteria below come from the event page (also listed on HireToday).
- Per the event page, **registration and submission both close 6 Dec 2026, 11:59 PM IST**; submit through the Participant Dashboard. Evaluation runs 7-14 Dec, finalist mentor connect is 15 Dec, and the finale in New Delhi is 20 Dec.
- The event page says **finalists** receive AI model credits. It does not promise credits during the build phase, so plan on free quotas.
- Submission contents: source code, setup instructions, sample outputs, validation evidence, a brief technical explanation, and (per the guide PDF) a walkthrough video.
- The guide does not say whether a team may submit more than once. Confirm with support+innodata@hack2skill.com before submitting two entries.

---

## How Track 2 Judging Maps to System Architecture

Although Track 2 has an open-ended spec ("select an image family, define a visual problem with practical impact, submit pipeline + outputs + model findings"), the Track 2 rubric on the official event page sets a very clear engineering bar:

| Judging Criterion | Weight | What Judges Look For in Track 2 |
| --- | :---: | --- |
| **Working Implementation & Repeatability** | **25%** | Seeded, end-to-end runnable pipeline (CLI / Python module / notebook) that deterministically regenerates identical images and tasks from a seed. |
| **Accuracy & Validation Evidence** | **25%** | Proof that generated ground-truth answers match what is actually visible in the rendered pixels (independent verifier, mutation/tamper tests, strict scoring). |
| **Meaningful Variation** | **20%** | Multiple distinct visual/reasoning skills, controllable difficulty knobs, balanced answers, and counterfactual pairs where visual edits change the gold answer. |
| **Originality & Engineering Judgement** | **15%** | Vision-indispensability checks (proving text-only guessing fails), nuisance invariance tests, and clean decoupling between rendering, verification, inference, and scoring. |
| **Practical Impact & Clarity** | **15%** | A real-world domain where visual misreads have operational cost, plus sharp diagnostic findings explaining *why* a model fails—not just an accuracy number. |

To hit all five criteria cleanly, divide Track 2 into **5 engineering parts**:

1. **Part 1:** End-to-End Visual Task Factory Architectures & Innodata's Evaluation Ecosystem
2. **Part 2:** Synthetic Image & Scene Generation Engines (by visual domain)
3. **Part 3:** Question Synthesis, Difficulty Knobs & Counterfactual Pairing
4. **Part 4:** Independent Verification, Anti-Shortcut Auditing & Strict Scorers
5. **Part 5:** Multimodal Evaluation Harnesses, Free Inference (`Colab` / `Kaggle` / `HF` / `Ollama`) & Failure Reports

---

## Part 1: End-to-End Task Factories & Innodata Ecosystem

Before picking a single chart or diagram library, study how complete Visual Task Factories wire **generation -> verification -> counterfactual pairing -> model evaluation -> diagnostic reporting** together.

### Relevant GitHub Repositories

| Repository | Type | Core Domain | End-to-End Architecture & Key Takeaways |
| --- | --- | --- | --- |
| [`geethatigulla/planproof`](https://github.com/geethatigulla/planproof) | Hackathon Reference (Track 2) | Architectural floor plans | **Pipeline:** `seed -> scene graph -> PNG -> pixel witness -> agreement gate -> task`. Stores `plans.jsonl`, `tasks.jsonl`, `clean/`, degraded `images/`, `manifest.json` (with SHA-256 hashes and rejection counts), and an HTML dashboard. **Standout feature:** Adds a *label-free* metamorphic check (`planproof check`) on arbitrary images and proves `gemini-3.5-flash-lite` assumes "top of page = North" (`0/42` when north arrow is turned vs `34/42` when rotated north-up). |
| [`sujal128005/Qwen`](https://github.com/sujal128005/Qwen) (`PixelProof`) | Hackathon Reference (Track 2) | 6 operational domains (`gauge`, `chart`, `wires`, `count`, `spatial`, `maze`) | **Pipeline:** `sample scene -> render -> G1 evidence margin check -> G2 pixel verifier -> G3 counterfactual twin -> G4 perceptual-hash dedup -> dataset -> cached eval -> HTML report`. Uses a clean `@register` `Family` plugin interface (`sample`, `render`, `question`, `answer`, `evidence`, `twin`, `verify`). Supports `ollama:`, OpenAI-compatible endpoints, and `blind:` text-only runs. |
| [`Pradhyut21/Panel_Proof`](https://github.com/Pradhyut21/Panel_Proof) | Hackathon Reference (Track 2) | Industrial water-pump instrument panels | **Pipeline:** Generates **triplets** (`Base` vs `Semantic edit` that flips state vs `Nuisance edit` like smaller font that preserves state). Cross-checks rules independently in Python and Rust. Evaluates matched conditions: `C0` (text only), `C1` (text + image), and `C3` (text + verified readings) to separate perception failure from rule-reasoning failure. |
| [`innodatalabs/redlite`](https://github.com/innodatalabs/redlite) | Innodata Official Tooling | Model evaluation harness | Innodata's own lightweight evaluation library (`NamedDataset`, `NamedMetric`, `NamedModel`, local web viewer `redlite server`, static HTML export via `redlite server-freeze`, Zeno upload). `planproof` plugs directly into `redlite` via a lightweight adapter so results can be browsed in Innodata's native UI. |

### What to Learn & Apply for Part 1

1. **Separate your pipeline into 4 deterministic artifacts:**
   - `scenes.jsonl`: exact structured ground truth (coordinates, values, topology, seed, difficulty knobs).
   - `images/` + `clean/`: clean PNGs (what the pixel verifier checks) and optional degraded/perturbed PNGs (what the model sees).
   - `tasks.jsonl`: question, strict format instruction, gold answer, tolerance, skill tag, difficulty tier, `twin_group`, and verifier witness record.
   - `manifest.json`: global seed, SHA-256 checksums for repeatability (`verify`), and rejection funnel counts.
2. **Never trust generation without a gate:** Even synthetic generators produce overlapping labels, unreadable ticks, or ambiguous geometry. Log how many candidates were rejected and why (`manifest.json`).
3. **Consider a tiny `redlite` export/adapter** (optional, ~50 lines of Python): saving results in a format inspectable with `redlite server` is an authentic touch specifically tailored to Innodata.

---

## Part 2: Synthetic Image & Visual Scene Generation Engines

Track 2 asks you to pick **one or more coherent image families** with practical real-world stakes. Below are the strongest GitHub projects organized by visual family.

### 2A. Charts, Plots & Data Visualizations

| Repository | Stack / Renderer | What It Generates | Key Engineering Ideas to Borrow |
| --- | --- | --- | --- |
| [`allenai/pixmo-docs`](https://github.com/allenai/pixmo-docs) (`CoSyn`) | Python dispatching **25 code-guided pipelines** (Matplotlib, Plotly, LaTeX, HTML, SVG, circuits) | Text-rich synthetic images across 8 categories (charts, tables, documents, diagrams, circuits, pointing) | **Modular renderer abstraction:** Clean CLI (`main.py -p PIPELINE -t TYPE -n COUNT`) isolating scene generation from backend renderer. Shows why HTML/LaTeX/Matplotlib outperform naive Pillow drawing for realistic visual density. |
| [`hewei2001/ReachQA`](https://github.com/hewei2001/ReachQA) | Matplotlib / Python plotting scripts | 3,000 reasoning-intensive charts + 20,000 QA pairs generated locally in ~3 minutes | **Code-as-Intermediary Translation:** Treat plotting code as the canonical scene specification. Knowing the exact arrays and Matplotlib code lets you derive multi-step arithmetic QA (differences, ratios, extrema, threshold crossing) with 100% accuracy. |
| [`NiteshMethani/PlotQA`](https://github.com/niteshmethani/plotqa) | Matplotlib + real-world tabular data + bounding-box metadata | 224,377 scientific plots (bar, line, dot-line) + 28.9M QA pairs | **Out-of-vocabulary numeric reasoning:** Avoid limiting answers to Yes/No or a fixed word list. Include computed real-valued answers (differences, averages across groups, ratios) that do not appear literally printed on the chart. |
| [`DataArcTech/ChartBench`](https://github.com/DataArcTech/ChartBench) | Unlabelled & labelled charts | Multi-type charts emphasizing **unlabelled** bars/lines | **Remove value annotations:** VLMs often cheat on charts via OCR when numbers are printed above bars. Removing data labels forces true visual scale/axis alignment (`Acc+` metric). |
| [`InternScience/ChartVLM`](https://github.com/InternScience/ChartVLM/) (`ChartX`) | Python chart code + CSV + text + PNG | 18 chart types × 22 domains (radar, boxplot, treemap, heatmap, candlestick, multi-axes) | **4-modality storage:** Store `(image, csv, code, description)` per sample so structural extraction (`SCRM`) and QA can be evaluated from the same artifact. |
| [`thunlp/ChartCoder`](https://github.com/thunlp/ChartCoder) & [`TencentARC/Plot2Code`](https://github.com/TencentARC/Plot2Code) | Matplotlib code <-> PNG | `<chart, executable_code>` pairs | **Reverse-task idea:** Beyond VQA, test chart-to-CSV or chart-to-code fidelity via execution matching. |

### 2B. Spatial, Geometric, Counting & Navigation Scenes

| Repository | Stack / Renderer | What It Generates | Key Engineering Ideas to Borrow |
| --- | --- | --- | --- |
| [`facebookresearch/clevr-dataset-gen`](https://github.com/facebookresearch/clevr-dataset-gen/) | Blender (3D) + pure-Python `question_engine.py` | 3D compositional scenes (`CLEVR_scenes.json`) + functional-program QA | **Clean separation of Scene vs QA Engine:** Image renderer outputs only a scene JSON (objects, coordinates, attributes). Question generation runs completely offline from that JSON using typed functional operators (`filter`, `relate`, `count`, `exist`). |
| [`Lizw14/Super-CLEVR`](https://github.com/lizw14/Super-CLEVR) | Blender + part hierarchies | Vehicles with hierarchical sub-parts + redundancy controls | **Controlled robustness axes:** Separately varies visual complexity, question redundancy (`--remove_redundant`), concept frequency skew, and part-level compositionality. |
| [`MingheShen/Ariadne`](https://github.com/MingheShen/Ariadne) | Python (`dataset_gene.py`) + base64 PNG mazes | Synthetic navigation mazes with exact path length & turn-count control | **Difficulty-knob design + deterministic verifier:** Explicitly tunes path length and number of turns to probe where VLM spatial planning collapses (`0%` beyond threshold step lengths), using path validity + target reachability as an exact verifier. |
| [`jiayuww/SpatialEval`](https://github.com/jiayuww/SpatialEval) | Synthetic maps, grids & mazes | 4 spatial tasks (`Spatial-Map`, `Maze-Nav`, `Spatial-Grid`, `Spatial-Real`) | **3-modality protocol (`TQA` / `VQA` / `VTQA`):** Evaluates the exact same spatial world in text-only, vision-only, and vision+text modes to expose visual bottlenecks vs reasoning bottlenecks. |
| [`psunlpgroup/VisOnlyQA`](https://github.com/psunlpgroup/VisOnlyQA) | Synthetic geometric & scientific figures | 12 geometric tasks (triangle, angle, length, area, intersections, 3D/chemistry shapes) | **Text/OCR-proof perception:** Crafts questions where reading printed letters cannot help—models must visually compare segment lengths, angles, or intersections. |

### 2C. Diagrams, Flowcharts, Tables, Calendars & Maps

| Repository | Stack / Renderer | What It Generates | Key Engineering Ideas to Borrow |
| --- | --- | --- | --- |
| [`nju-websoft/FlowGen`](https://github.com/nju-websoft/FlowGen) | Multi-backend (`Mermaid`, `Graphviz`, `PlantUML`, `Diagrams`) driven by `examples.yaml` | Flowcharts with `<node, label, node>` graph triplets + PNGs | **Graph-topology difficulty knobs:** Explicitly parameterizes node `order`, `split_arrow`, `merge_arrow`, `branch` factor, `nest`ed subgraphs, `density` (edge/node ratio), AND `scanned_style_difficulty` (visual degradation). Great blueprint for diagram factories. |
| [`herbit2004/FlowSight-Dataset`](https://github.com/herbit2004/FlowSight-Dataset) | Mermaid `.mmd` -> PNG + JSON QA | Real, Meaningful synthetic, Chaos, and **Misleading (counterfactual)** flowcharts | **4-way dataset split:** Compares realistic synthetic flows against deliberately incoherent (`Chaos`) and subtly falsified (`Misleading`) flows. |
| [`Jo-Pan/FlowLearn`](https://github.com/jo-pan/flowlearn) & [`flowvqa/flowvqa`](https://github.com/flowvqa/flowvqa) | Mermaid / custom scripts | Simulated & scientific flowcharts with node-counting, OCR & decision-path QA | **Multi-skill breakdown:** Separates node counting, OCR label reading, and conditional path tracing (`Yes/No` branch traversal). |
| [`naver-ai/tablevqabench`](https://github.com/naver-ai/tablevqabench) | HTML/CSS stylesheet + table renderer | Visual table QA (spanning merged cells, multi-row headers, numeric lookups) | **HTML/CSS -> Playwright/Pillow rendering:** Using styled HTML/CSS rendered via headless Chromium or WeasyPrint gives crisp, realistic invoices, tables, schedules, or UI panels with exact DOM bounding-box truth. |
| [`KevinFleischer/vccbenchmark`](https://github.com/KevinFleischer/vccbenchmark) | `.ics` calendar source -> 3 apps × 3 capture conditions | Calendar week views exercising overlaps, short intervals, truncated titles, and 15° perspective photos | **Domain-specific visual edge cases + fair scoring:** Deliberately stresses identical-start overlaps, cross-hour spans, and truncated text; computes a "recoverable maximum" per render and reports FP/FN hallucinations separately. |
| [`clovaai/synthtiger`](https://github.com/clovaai/synthtiger) & [`clovaai/donut`](https://github.com/clovaai/donut) (`SynthDoG`) | Python + Pillow/OpenCV + `synthtiger` | Synthetic text/document images with character masks, bboxes, and realistic blur/noise/perspective | **Visibility gating & post-processing:** Built-in foreground/background visibility checks (`visibility_check`) plus realistic document aging (skew, texture, JPEG compression) to test robustness. |
| [`fscdc/ReasonMap`](https://github.com/fscdc/ReasonMap) & [`SIGMME/OmniMapBench`](https://github.com/SIGMME/OmniMapBench) | Transit/map graphics + station tables | Route tracing, hop counting, transfer finding, sorting & multi-choice map QA | **Graph-backed visual maps:** Any custom transit map, circuit, or network layout backed by a NetworkX graph gives instant exact shortest paths, transfer counts, and disconnected-component checks. |

### 2D. Low-Level Perception & Edge-Case Visual Stress Tests

| Repository | Stack / Renderer | What It Tests | Key Engineering Ideas to Borrow |
| --- | --- | --- | --- |
| [`VLMsAreBlind/Benchmark`](https://github.com/VLMsAreBlind/Benchmark) / [`anguyen8/vision-llms-are-blind`](https://github.com/anguyen8/vision-llms-are-blind) | Lightweight Python (Matplotlib / Pillow) | 7 absurdly simple tasks: line intersections, overlapping/touching circles, circled letters, Olympic-style overlapping circles, nested squares, blank grid rows/cols, colored path tracing | **High-impact, low-cost stress tests:** Proves that frontier VLMs behave "myopically" when primitives touch, overlap, or lack text anchors (e.g., blank grids vs text-filled grids). Sweeps resolution and line thickness as controllable knobs. |
| [`tsb0601/MMVP`](https://github.com/tsb0601/MMVP) | Paired visually similar images | 9 systematic VLM failure patterns (orientation, presence, state, counting, viewpoint, color, text, spatial, perspective) | **Failure-pattern taxonomy:** Instead of generating random questions, organize your task families around specific failure modes (e.g., orientation, occlusion, counting, relative state). |

---

## Part 3: Question Synthesis, Difficulty Control & Anti-Leakage Pairing

Generating images is only half of a Task Factory. The **20% Meaningful Variation** and **15% Originality** weights reward *how* you generate questions, balance answer priors, and prove tasks cannot be guessed without seeing the image.

### Relevant GitHub Repositories & Mechanisms

| Mechanism | Reference Repos | How It Works & Why It Matters |
| --- | --- | --- |
| **Scene-Graph Functional Programs** | [`facebookresearch/clevr-dataset-gen`](https://github.com/facebookresearch/clevr-dataset-gen/) | Each question template pairs natural-language paraphrases (`synonyms.json`, optional bracketed clauses) with an executable AST/program over `scene.json` plus parameter constraints and rejection sampling. Guarantees 100% answer accuracy and zero manual labeling. |
| **Structural + Visual Difficulty Knobs** | [`nju-websoft/FlowGen`](https://github.com/nju-websoft/FlowGen), [`MingheShen/Ariadne`](https://github.com/MingheShen/Ariadne), [`geethatigulla/planproof`](https://github.com/geethatigulla/planproof), [`sujal128005/Qwen`](https://github.com/sujal128005/Qwen) | Separate **semantic/structural difficulty** (number of items, branching depth, unlabelled ticks, indirect rule hops) from **visual difficulty** (resolution, line thickness, overlapping labels, rotation, JPEG compression/blur). Record every knob per task so you can plot accuracy curves per knob. |
| **Counterfactual / Minimal-Pair Twins** | [`didizhu-judy/VisualFLIP`](https://github.com/didizhu-judy/VisualFLIP), [`JingyuSunUOE/counterfactual-vlm-benchmark`](https://github.com/JingyuSunUOE/counterfactual-vlm-benchmark), [`tianyi-lab/HallusionBench`](https://github.com/tianyi-lab/HallusionBench/), [`sujal128005/Qwen`](https://github.com/sujal128005/Qwen), [`Pradhyut21/Panel_Proof`](https://github.com/Pradhyut21/Panel_Proof) | Generate **paired images** `(Img_A, Img_B)` with the **exact same question text** `Q`, where one minimal visual edit flips the truth from `Ans_A` to `Ans_B`. Score **Pair Accuracy** (both right) and **Collapse Rate** (model repeats the same answer on both). A blind text-only baseline automatically gets `0%` pair accuracy! |
| **Nuisance / Answer-Preserving Controls** | [`Pradhyut21/Panel_Proof`](https://github.com/Pradhyut21/Panel_Proof), [`didizhu-judy/VisualFLIP`](https://github.com/didizhu-judy/VisualFLIP), [`geethatigulla/planproof`](https://github.com/geethatigulla/planproof) | Pair a base image with an edit that **does not change the answer** (font size, color theme, padding/border, lossless vs JPEG, harmless distractor icon). If the model flips its prediction, you expose brittleness; if it refuses to flip on a *semantic* edit, you expose language-prior bias. |
| **Answer-Distribution Balancing** | [`geethatigulla/planproof`](https://github.com/geethatigulla/planproof), [`Pradhyut21/Panel_Proof`](https://github.com/Pradhyut21/Panel_Proof) | Audit answer frequencies across your generated dataset! `PlanProof` caught an early `40%` majority-class shortcut (`eval --provider prior`) and rebalanced sampling down to `26.9%`. `PanelProof` audited whether `ALARM=on` correlated with `CONTRADICTION` (`28pp` skew) and created balanced diagnostic slices. |

---

## Part 4: Independent Verification, Anti-Shortcut Auditing & Strict Scorers

The **25% Accuracy & Validation** score is won here. Judges do not want to take your word that your rendered image actually reflects your JSON ground truth.

### Relevant GitHub Repositories & Validation Patterns

| Validation Layer | Reference Repos | Concrete Implementation Pattern |
| --- | --- | --- |
| **1. Readability & Margin Gates (Pre-Accept)** | [`sujal128005/Qwen`](https://github.com/sujal128005/Qwen) (`G1`), [`geethatigulla/planproof`](https://github.com/geethatigulla/planproof) (`factory.py`), [`Pradhyut21/Panel_Proof`](https://github.com/Pradhyut21/Panel_Proof) (`check_layout`) | Before emitting a task, reject degenerate scenes: labels colliding (`bbox` IoU > 0), wire crossing angles `< 32°`, room aspect ratios `> 3.2`, runner-up comparison margin `< 12%` (prevents human/model ambiguity on "largest bar"), or direction angles within `12°` of a compass boundary. |
| **2. Independent Pixel / Raster Witness** | [`geethatigulla/planproof`](https://github.com/geethatigulla/planproof) (`witness.py`), [`sujal128005/Qwen`](https://github.com/sujal128005/Qwen) (`G2`), [`Pradhyut21/Panel_Proof`](https://github.com/Pradhyut21/Panel_Proof) | Build a **separate verifier function that reads ONLY the rendered PNG pixels** (using `numpy` / `Pillow` / `cv2`, with zero access to the generator's `scene.json`) and re-derives the key visual facts (e.g., bar heights by column pixel scan, needle angle by dark-pixel ray projection, connected components/regions, grid cell occupancy, colored edge endpoints). Keep the task **only if Pixel Witness == Scene Truth**. |
| **3. Mutation & Tamper Self-Test** | [`geethatigulla/planproof`](https://github.com/geethatigulla/planproof) (`selftest` / `verify`) | Deliberately corrupt rendered images (delete a bar/wall/edge, flip a value, shift a pointer) while keeping the old answer key, and verify that your pixel witness **catches 100% of corruptions** and rejects them. Also store SHA-256 hashes of every image + `tasks.jsonl` so any hand-edit fails `verify`. |
| **4. Blind & Leakage Controls (`MG` / `ML`)** | [`MMStar-Benchmark/MMStar`](https://github.com/MMStar-Benchmark/MMStar), [`KaihuaTang/Self-Critical-Inference-Framework`](https://github.com/KaihuaTang/Self-Critical-Inference-Framework) (`DRBench`), [`jiayuww/SpatialEval`](https://github.com/jiayuww/SpatialEval) | Always evaluate the target VLM in two modes on the exact same prompts: **Visual (`image + question`)** and **Blind (`question only`, or black/blank image)**, plus **Majority-Class Prior**. The gap (`Visual Accuracy - Blind Accuracy`) is your **Multimodal Gain**, proving the image is truly required. |
| **5. Label-Free Metamorphic Invariance** | [`geethatigulla/planproof`](https://github.com/geethatigulla/planproof) (`planproof check`) | Apply truth-preserving transforms (adding borders, rotating an invariant view, JPEG compression) to *any* image (even unlabelled real-world images). If a VLM changes its answer between transforms, it is provably wrong at least once without needing ground-truth labels. |
| **6. Strict Deterministic Scorer** | [`sujal128005/Qwen`](https://github.com/sujal128005/Qwen), [`geethatigulla/planproof`](https://github.com/geethatigulla/planproof), [`vis-nlp/ChartQAPro`](https://github.com/vis-nlp/ChartQAPro), [`KevinFleischer/vccbenchmark`](https://github.com/KevinFleischer/vccbenchmark) | Enforce a strict output format (e.g. final line `ANSWER: <val>` or JSON), normalize clean equivalents (`"three"` -> `3`), **score hedges (`"2 or 3"`, `"N or NE"`) as `0`**, use resolution-aware numeric tolerances (`<= 0.45 * tick_step` so off-by-one tick always fails), and avoid needing an LLM-as-a-judge. |

---

## Part 5: Multimodal Evaluation Harnesses, Free Inference & Failure Reports

You do **not** need paid API keys to run VLM evaluations and produce high-signal findings. However, the brief asks for **frontier** multimodal models, so small open models alone are not enough; see **Model Access Plan** below.

### Relevant GitHub Repositories

| Repository | Purpose | How It Helps You (Especially on Free Kaggle / Colab T4 GPUs) |
| --- | --- | --- |
| [`QwenLM/Qwen2.5-VL`](https://github.com/QwenLM/Qwen2.5-VL) (`qwen-vl-utils`) & [`huggingface/transformers`](https://github.com/huggingface/transformers/blob/main/docs/source/en/model_doc/qwen2_5_vl.md) | Official open-weight VLM inference | **`Qwen/Qwen2.5-VL-3B-Instruct`** fits comfortably on a free **16 GB T4 GPU** (Kaggle or Google Colab) with zero API cost. `qwen-vl-utils` lets you explicitly control `min_pixels` and `max_pixels` (`N * 28 * 28`)—which itself can be a knob/experiment in your report (showing whether higher token resolution rescues fine visual errors!). |
| [`open-compass/VLMEvalKit`](https://github.com/open-compass/VLMEvalKit) & [`oumi-ai/VLMEvalKit`](https://github.com/oumi-ai/VLMEvalKit) | Standard multi-VLM benchmark runner | Supports custom TSV datasets (`image` base64 + `question` + `answer`), automatic Hugging Face model loading (`--pass-custom-model Qwen/Qwen2.5-VL-3B-Instruct`), vLLM batch acceleration, and built-in VQA/ANLS/relaxed-accuracy scoring helpers. |
| [`EvolvingLMMs-Lab/lmms-eval`](https://github.com/EvolvingLMMs-Lab/lmms-eval) | Task-YAML VLM evaluation framework | Clean YAML task pattern (`doc_to_messages`), native `qwen2_5_vl` and `huggingface` backends, plus reproducible JSONL result logging. |
| [`fscdc/ReasonMap`](https://github.com/fscdc/ReasonMap) & [`sujal128005/Qwen`](https://github.com/sujal128005/Qwen) | Lightweight decoupled `infer.py` + `score.py` | **Great small-team pattern:** Decouple GPU inference (`infer.py` saves raw outputs to cached `responses.jsonl` with resume support) from CPU scoring & reporting (`score.py` / `report.py`). That way you run GPU inference once on Kaggle/Colab, commit `responses.jsonl`, and iterate on scoring, error taxonomy, and HTML plots locally with no GPU needed. |
| [`jonathan-roberts1/zerobench`](https://github.com/jonathan-roberts1/zerobench) | Consistency & frontier eval metrics | Tracks `pass@1`, `pass@5`, and `pass^5` (consistency across repeated samples) rather than single-shot luck. |

### Free Model & Compute Options (open weights on Kaggle / Colab)

| Option | Model Example | Where It Runs | Practical Notes |
| --- | --- | --- | --- |
| **Hugging Face `transformers` on Kaggle / Colab (Recommended)** | `Qwen/Qwen2.5-VL-3B-Instruct` | Free Kaggle / Colab T4 (16 GB VRAM) | No API key needed; weights download directly from Hugging Face Hub. Strong OCR/chart/diagram baseline. Can also compare against a smaller/older model (e.g., `vikhyatk/moondream2` or `HuggingFaceTB/SmolVLM-Instruct`) to show cross-model findings! |
| **Ollama (Local / Colab)** | `qwen2.5vl:3b` (`3.2 GB`), `moondream` (`1.7 GB`) | Local PC or Colab terminal (`ollama serve`) | Exposes OpenAI/REST API at `http://localhost:11434`. Good if you want unified HTTP client code, though slower on CPU-only laptops (`16 GB` RAM without NVIDIA GPU). |
| **Cached JSONL Replay** | Any saved `responses.jsonl` | Anywhere (offline CPU) | Every top Track 2 project (`planproof`, `PixelProof`, `ReasonMap`) caches model responses to disk so judges can re-run `verify`, `score`, and `report` in seconds with zero GPU or keys. |

---

## Model Access Plan (frontier + open weights)

The brief says to evaluate **frontier multimodal models**. Use a two-tier plan. All limits below come from third-party pages dated Dec 2026 or from vendor docs and can change; check each service before relying on it. Keep the eval set small enough (about 150-300 questions per model, with cached `responses.jsonl`) to fit free quotas.

### Tier 1: Frontier models via free quotas

| Route | Models | Limits and caveats | Source |
| --- | --- | --- | --- |
| **Kaggle Community Benchmarks** (`kaggle_benchmarks` SDK inside a Kaggle notebook; `llm.prompt(text, image=...)`) | Gemini, Claude, Qwen, DeepSeek (OpenAI not supported). A public leaderboard lists Gemini 3 Flash Preview, Claude Opus 4.6, DeepSeek V3.2, Gemma 4 31B | Free within quota (quota not published). Needs a phone-verified account; accounts created after 15 Dec 2025 need extra identity verification. List current models with `list(kbench.llms.keys())` | [Kaggle docs](https://www.kaggle.com/docs/benchmarks), [Google blog](https://blog.google/innovation-and-ai/technology/developers-tools/kaggle-community-benchmarks/) |
| **Google AI Studio API key** | Gemini 3.x Flash / Flash-Lite, Gemma 4 26B A4B and 31B (vision) | No card. Quotas are per project and shown only in AI Studio; one third party measured about 5-15 requests/min and 20-500 requests/day depending on model (Sep 2026). Unpaid-tier prompts may be used for training, which is fine for synthetic images. `google-genai` is already installed locally | [free-llm-api-deals](https://github.com/RomeroYang/free-llm-api-deals), [free-llm.com](https://free-llm.com/api/google-ai-studio) |
| **OpenRouter free** | `nvidia/nemotron-3.5-super-vl:free` | About 20 requests/min, 50 requests/day below $10 credits | [freeinference.dev](https://freeinference.dev/free-vision-api/) |
| **NVIDIA NIM trial credits** | `nvidia/nemotron-3.5-super-vl-120b-a12b` | Trial credits at signup | same |
| **OVHcloud AI Endpoints** | `qwen3-vl-30b-a3b`, `qwen-3-5-397b`, `mistral-small-3-2-24b-instruct-2506` | About 2 requests/min per IP | same |
| **Z.AI / ModelScope** | GLM-4.6V-Flash (1,000/day); InternVL3.5-241B-A28B (30 requests/min) | Free tier, limits change | same |

Recommended: run the **Kaggle benchmarks route first** (frontier models, images supported, no GPU needed) and add one Google AI Studio model as a second frontier data point.

### Tier 2: Open-weight models on Kaggle (2x T4) or Colab (T4), no key needed

T4 GPUs do not support bf16 well; use `float16` or 4-bit. Always test that a model loads before committing to it, and confirm exact Hugging Face repo IDs. Only IDs marked "confirmed" were seen on the cited pages.

| Family | Sizes and IDs | License | Notes for a 16 GB T4 |
| --- | --- | --- | --- |
| **Qwen3-VL** | `Qwen/Qwen3-VL-4B-Instruct` (confirmed); 2B, 8B also exist | Apache 2.0 | 4B needs about 8.3 GB in FP16 or 2.1 GB at INT4. Needs a recent `transformers` |
| **Qwen2.5-VL** | `Qwen/Qwen2.5-VL-3B-Instruct` (confirmed, has a Kaggle T4 notebook); 7B | Apache 2.0 (3B: check card) | Use `float16`; `min_pixels`/`max_pixels` is a resolution knob |
| **Qwen3.5** | 0.8B to 27B dense, vision in every size (per one Oct 2026 guide) | Apache 2.0 | The 9B is the suggested pick for one 16 GB GPU; verify repo IDs |
| **Gemma 4** | `google/gemma-4-E2B-it`, `google/gemma-4-E4B-it`, `google/gemma-4-31B-it` (confirmed); 12B Unified and 26B A4B also exist | Apache 2.0, ungated per Hub records | E4B weights are about 16 GB including embeddings, so use 4-bit; 26B/31B need 4-bit on 2x T4 or use the API |
| **InternVL3.5** | HF-native `-HF` checkpoints, 1B to 38B | Apache 2.0 | About 3 GB (4B) and 6 GB (8B) at 4-bit; no remote code, no token |
| **MiniCPM-V 4.6** | 1.3B | Apache 2.0 | Smallest practical option |
| **Ministral 3** | 3B, 8B, 14B | Apache 2.0 | Mistral's vision-capable small models |
| **Molmo2** | 4B, 8B | Apache 2.0 | Trained on published data; good pointing and grounding |
| **GLM-4.6V-Flash** | 9B | MIT | Verify load on T4 |
| **SmolVLM2 / Granite Vision / LFM2.5-VL** | `HuggingFaceTB/SmolVLM2-2.2B-Instruct`; Granite Vision 4.1 4B; LFM2.5-VL 3B | Apache / Apache / LFM Open | Small extra comparisons |
| **Phi-4-reasoning-vision** | 15B | MIT | About 9 GB at 4-bit; risky on T4 |

Suggested set for tonight: **1-2 frontier models** (Tier 1) plus **Qwen3-VL-4B, InternVL3.5-4B or 8B, and Gemma 4 E4B (4-bit)** as three open families. If a model fails to load, drop it and say so in the write-up.

Sources: [UVLM InternVL3.5 note](https://urbangeoanalytics.com/uvlm-3-2-0-internvl-backend/), [vdf.ai VLM guide](https://vdf.ai/blog/best-local-vision-models/), [Hugging Face Gemma 4 post](https://huggingface.co/blog/gemma4), [Inferbase Qwen3-VL-4B](https://inferbase.ai/models/qwen3-vl-4b-instruct), [Kaggle Qwen2.5-VL notebook](https://www.kaggle.com/code/laxmankusuma/qwen2-5-vl-3b-instruct).

---

## Recommended Blueprint to Build Next (Synthesizing All 5 Parts)

To stand out from teams submitting generic `matplotlib` bar charts, combine the strongest proven patterns from the repos above into **one cohesive, high-impact domain**:

### Pick an Underserved, Real-World Visual Domain
Avoid duplicating **floor plans** (`planproof`) or **pump gauges** (`PanelProof`). Fast, high-impact domains you can render deterministically in pure Python (`Pillow` / `matplotlib` / `networkx` / `cairosvg`) in a few hours include:

1. **Gantt / Project & Shift Scheduling Grids** (inspired by [`KevinFleischer/vccbenchmark`](https://github.com/KevinFleischer/vccbenchmark) + [`Tencent-Hunyuan/PlanningBench`](https://github.com/Tencent-Hunyuan/PlanningBench)):
   - **Real impact:** Scheduling clashes, overlapping shifts, dependency violations, capacity breaches, and unlabelled timeline ticks.
   - **Skills:** Interval reading without printed timestamps, overlap detection, critical-path / gap duration math, resource-row matching, dependency arrow tracing.
   - **Pixel witness:** Scan exact row RGB bands for colored task bars + X-axis tick columns to independently recover `[start, end]` intervals and verify no overlapping labels.
   - **Counterfactual twins:** Shift one task bar by 1 slot to create/resolve a conflict while keeping the question identical.
   - **Nuisance edit:** Change palette/row height/gridline style without changing start/end times.

2. **Circuit / Network / Dependency Topology & Routing Diagrams** (inspired by [`nju-websoft/FlowGen`](https://github.com/nju-websoft/FlowGen) + [`VLMsAreBlind/Benchmark`](https://github.com/VLMsAreBlind/Benchmark) + [`fscdc/ReasonMap`](https://github.com/fscdc/ReasonMap)):
   - **Real impact:** Misreading crossed wires/pipes, status switches, or directed edges causes wrong root-cause analysis in SRE/network/engineering diagrams.
   - **Skills:** Edge following across crossings, shortest hop path with blocked nodes, downstream impact counting, switch-state logic.
   - **Pixel witness:** Trace colored edge pixels / verify node bounding boxes and crossing angles `>= 30°`.

3. **Unlabelled Multi-Series / Dual-Axis Operational Charts & Anomaly Audits** (inspired by [`DataArcTech/ChartBench`](https://github.com/DataArcTech/ChartBench) + [`hewei2001/ReachQA`](https://github.com/hewei2001/ReachQA)):
   - **Real impact:** Dashboard monitoring (SLA breaches, dual-axis misreads, stacked bar totals vs segment heights).
   - **Skills:** Reading values *without* printed numbers, dual-Y-axis matching (which series uses left vs right axis), threshold crossing counts, stacked-bar delta vs cumulative height.
   - **Pixel witness:** Recover bar/marker Y-pixel centers relative to Y-axis tick pixels and verify bar spacing/no occlusion.

### Minimum Checklist for a Top-Tier Track 2 Submission

1. **Seeded Generator (`generate`):** Emits `clean/`, `images/`, `scenes.jsonl`, `tasks.jsonl`, and `manifest.json` deterministically from `--seed`.
2. **Independent Pixel Witness + Self-Test (`verify` / `selftest`):** Recomputes ground-truth facts from rendered PNG pixels only; proves `100%` detection when a test deliberately corrupts PNGs while keeping old labels.
3. **Counterfactual Twins + Nuisance Pairs:** Every base question has a minimal visual twin that flips the answer (measuring **Pair Accuracy** and **Collapse Rate**) plus an answer-preserving style perturbation.
4. **Difficulty Knobs + Answer Balancing:** At least 3 explicit knobs (e.g., density/item count, label removal/abbreviation, visual noise/overlap/rotation) with balanced answer distributions checked by a `prior` baseline.
5. **Dual-Mode Kaggle/Colab Inference (`infer.py`) + Cached Replay (`score.py` / `report.py`):**
   - Run at least **one frontier model** and **two open-weight models from different families** (see **Model Access Plan**) **with image**, **blind (text-only)**, and on **counterfactual/nuisance twins**.
   - Save `responses.jsonl` so `score.py` and `report.py` run offline on any laptop.
6. **Sharp Findings Report:** Break accuracy down by **skill**, **difficulty knob**, **error type** (`off_by_one`, `language_prior_collapse`, `nuisance_flip`, `unparsed`), and **one controlled causal ablation** proving *why* the model breaks (e.g., removing tick labels or rotating/shifting an axis).

---

## Candidate Image Families (all options reviewed, 6 Dec 2026)

Ranked against the brief: synthetic with exact answers, vision required, independent verification, practical impact, and buildability before 11:59 PM IST.

| Rank | Family | Application | Answer source | Buildable tonight | Main risk |
| --- | --- | --- | --- | --- | --- |
| 1 | **Unlabelled operational charts** (dual-axis, stacked, SLA thresholds) | Dashboard monitoring | Generator arrays; pixel scan of bars against axis ticks | Yes | Chart-only domains are common; the SLA framing must carry originality |
| 2 | **Gantt / shift-scheduling grids** | Staffing and project plans | Interval table; pixel scan of bar bands | Yes | A text-based shift-scheduling planning benchmark already exists on Kaggle ([example](https://kaggle-agi-progress-2026.nicklothian.com/)); our angle must be visual reading |
| 3 | **Synthetic transit / subway maps** (blocked segments, transfers) | Routing and logistics | Graph from the generator (`networkx`); colored-path pixel check | Yes | [VLMs Are Blind](https://vlmsareblind.github.io/) already has a subway path-counting task, so add a twist |
| 4 | **ECG strip heart-rate estimation** | Clinical decision support | Beat count from the generated signal | Maybe | Medical framing (rate estimation, not diagnosis); realistic signal rendering takes time |
| 5 | **Network / pipeline topology diagrams** | Incident response | Graph from the generator; edge-pixel tracing | Maybe | Same node-link rendering as transit maps, so less variety if both are built |

Other options reviewed and set aside: invoices and forms (mostly text reading, crowded space: [EuroDocBench](https://github.com/sinceaihq/eurodocbench), [saudi-einvoice-synth](https://github.com/Bayanat-Labs/saudi-einvoice-synth)); UI dashboards and screenshots ([MolmoPoint-GUISyn](https://github.com/allenai/MolmoPoint-GUISyn), needs a headless browser); circuit schematics ([CircuitSense](https://github.com/xz-group/CircuitSense)) and P&IDs (SynthPID code not yet released); grid shape VQA ([GridVQA](https://github.com/AikyamLab/grid-vqax)), too abstract; driving and 3D scenes (CARLA, Blender, AI2-THOR), too heavy; real satellite imagery and OpenStreetMap panels, which use real data and do not fit the synthetic requirement.

## Two-Family Strategy (shared core, two plugins)

The team wants to build two families and keep the one with the stronger results. Keep the core shared so a second family costs hours, not a second project:

- **Shared core:** seeded generator interface, `manifest.json` with SHA-256 hashes, task schema, strict scorer, blind and prior baselines, `infer.py` (frontier and open models), `score.py`, `report.py`, self-test harness.
- **Per-family plugin:** `sample`, `render`, `question`, `answer`, `witness` (pixel-only check), `twin` (counterfactual), `nuisance`.
- **Proposed pair:** unlabelled operational charts (value reading) plus transit maps with blocked segments (path tracing). They exercise different visual skills, which supports the "Meaningful Variation" criterion.
- **Decision rule:** after a pilot run on each family, keep the one with clearer model failures, cleaner witness and self-test results, and a stronger application story. If both are solid, submit one repository with both families.
- **Open question:** the guide does not say whether two separate entries are allowed. Ask support+innodata@hack2skill.com before submitting twice.
