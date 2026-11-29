# DS 684 Assignment 3 replication package

This study uses automated document analysis (ADA) to examine publicly documented factuality limitations and automated instrumented evaluation (AIE) to test whether model answers are supported by supplied records. The Gemini API run is complete. Python 3.10+ runs the pipeline with no third-party dependencies.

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

