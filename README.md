# DS 684 Assignment 3 replication package

The study measures documented factuality limitations (ADA) and answer grounding on a frozen held-out set (AIE). The accompanying paper is a draft pending live results. Python 3.10+ runs the pipeline with no third-party dependencies.

```powershell
python evaluate.py ada ada_output
# Load GEMINI_API_KEY into this shell from your own credentials manager.
python evaluate.py live runs/study01 --repeats 2
python evaluate.py replay runs/study01
```

The live command makes up to 144 Gemini Developer API calls: 36 cases × two models × two repetitions. The directory must be new. The two model IDs are specified in evaluate.py. If access fails, the run retains the attempted rows. Resolve access and pick a fresh directory for another fixed-protocol run. A different model needs matching documentary scope and must be reported as a protocol amendment. Keep the key out of prompts, files and GitHub. A terminal without the key stops before contacting the API.

ADA reads frozen source excerpts and writes their locations, classifications and SHA-256 hash. AIE saves the session settings, complete raw API returns and errors to JSONL, response labels to CSV, counts and paired estimates to JSON, and an SVG chart. Replay uses the saved responses and never contacts an API. It regenerates the derived files in the same directory.

Before finalizing the report, review all mismatches, unsupported assertions and malformed answers against the record. Independently annotate a blinded sample spanning both models and all three strata, record agreement and disagreements, and retain the original automated labels. Complete both model rows with observed denominators, the figure, paired comparison and two actual response examples. Put the final code and de-identified run evidence in your submission repository and link it from the paper. Keep the TA repository attribution separately in the references.

TA pipeline reference: https://github.com/TheFlashhhh/llm_safety_evaluation_pipeline (slide 17, TA_DEMO.md). This implementation follows the documented data flow and uses a deterministic reference judge for short codes.


To continue an interrupted Gemini run, use `python evaluate.py resume runs/study01`. The default delay is 15 seconds per request. Successful responses are reused. Failed requests can be retried while the original attempts stay in the JSONL log. Run only one process per output directory.
