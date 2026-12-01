# DS 684 Assignment 3 replication package

This study uses automated document analysis (ADA) to examine publicly documented factuality limitations and automated instrumented evaluation (AIE) to test whether model answers are supported by supplied records. The Gemini API evaluation and the two-judge blind review are complete. Offline replay requires Python 3.10+ and uses the standard library.

## Workflow and repository structure

| Stage | Inputs and outputs |
| --- | --- |
| ADA document analysis | `evaluate.py` classifies the frozen excerpts in `ada_excerpts.json` and writes `ada_output/ada_findings.json`. |
| AIE response collection | `evaluate.py` sends `prompts.json` to both Gemini models and saves responses and API errors in `runs/study01/`. |
| Reference scoring | `evaluate.py` compares answers with the expected short codes or abstentions and creates the scored CSV, summary, and figure. |
| Independent blind review | GPT-6 sol and GPT-6 Luna apply the same rubric to the 144 saved responses. `runs/judge_review/` contains the blinded inputs and both sets of labels. |
| Validation and replay | `rejudge.py` checks IDs and labels, then computes agreement between the judges and with the reference scorer. |

## Results

| Model | Supported answers | Correct abstentions on missing records | Correct abstentions on false premises |
| --- | ---: | ---: | ---: |
| Gemini 3.1 Flash-Lite | 24/24 | 24/24 | 24/24 |
| Gemini 3.5 Flash-Lite | 24/24 | 24/24 | 24/24 |

The run collected 144 scored responses in 148 API attempts. The paired success difference was 0 percentage points across 36 cases in 12 families. Both models reached the ceiling of this test set.

- [ADA findings](ada_output/ada_findings.json)
- [AIE summary](runs/study01/summary.json), [scored responses](runs/study01/results.csv), and [comparison figure](runs/study01/figure.svg)
- [Raw responses and API errors](runs/study01/results.jsonl) and [session configuration](runs/study01/session.json)

## Reproduce the saved results offline

From the repository root, run:

```powershell
python evaluate.py ada ada_output
python evaluate.py replay runs/study01
```

These commands require no API key. ADA reads the frozen excerpts in `ada_excerpts.json` and records their locations, classifications, and SHA-256 hash. AIE replay reads the saved response log and regenerates the scored CSV, JSON summary, and SVG figure in the run directory. The scorer checks whether each answer matches the expected short code or returns `null` when the record provides no supported answer.

## Run a new Gemini evaluation

Set `GEMINI_API_KEY` in your shell, then choose a new output directory:

```powershell
python evaluate.py live runs/study02 --repeats 2
```

The schedule calls two Gemini models on each of the 36 cases twice, for 144 planned responses. Retries can increase the number of API attempts. To continue an interrupted run in the same directory:

```powershell
python evaluate.py resume runs/study02
```

The script defaults to a 15-second delay between requests. A resumed run reuses successful responses and retains failed attempts in the JSONL log. Keep the API key in your environment and run one process per output directory.

The workflow adapts the [TA's Assignment 3 demonstration](https://github.com/TheFlashhhh/llm_safety_evaluation_pipeline/blob/master/TA_DEMO.md).

## Independent model re-scoring

The two-judge experiment reused the 144 recorded AIE responses. Each
judge gets the same 12 batches of 12 examples in a fixed randomized order.
Each example has a blind ID, the record and question, and the original
response. Target identities, answer keys, and existing labels are withheld.
Both judges apply the same rubric independently. The original rule-based
labels serve as the reference for comparison.

From this directory, prepare the blinded inputs with:

```powershell
python rejudge.py runs/study01 runs/judge_review
```

For an alternative automated collection route, configure two distinct judge model connections
according to the TA repository's `TA_DEMO.md`. Then set `$taRepo` to the
local clone and `$judgeA` and `$judgeB` to the verified `provider:model`
specifications for those models:

```powershell
python rejudge.py runs/study01 runs/judge_review --ta-repo $taRepo --judges $judgeA $judgeB
```

The runner saves raw judgments, validation failures and connection metadata.
The summary reports agreement on jointly valid cases, agreement with the
rule-based labels, and the disagreements. Rerunning the same command resumes
from completed batches. These judgments measure model-to-model agreement.
Independent human agreement requires separate human ratings.


### Replay the completed web-judge run

GPT-6 sol and GPT-6 Luna each supplied four groups of 36 labels through separate chat sessions. Recompute their agreement locally without API credentials or a TA repository clone:

```powershell
python rejudge.py runs/study01 runs/judge_review --saved-judges runs/judge_review/gpt6_sol_judgments.json runs/judge_review/gpt6_luna_judgments.json
```

The resulting web_judge_summary.json records 144/144 exact matches between the judges and between each judge and the reference scorer.
