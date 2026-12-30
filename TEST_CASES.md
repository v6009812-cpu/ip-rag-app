# Document review tool · verification cases

[Application source](app.py) · [Automated checks](tests/test_review.py) · [Execution report](TEST_REPORT.md)

A reviewer needs to know where an answer came from and when the software cannot support it. These checks follow a document from input readiness to the returned evidence. They exercise software components, not a CT scanner or a clinical workflow.

## Test basis and review criteria

| Reference | Objective | Design technique |
|---|---|---|
| G | Start only when all five prerequisites hold | Change one condition at a time from a valid baseline |
| P | Keep source locations stable through parsing | Blank middle page and values adjacent to the 30-character cut-off |
| R | Preserve evidence identity when ranks change | Reverse ordering, conflicting scores and zero score range |
| E | Check response handling against current behaviour | Positive, missing, malformed and unavailable inputs |
| V | Evaluate resilience to unexpected model output | Negative tests based on the verbatim evidence rule and proposed safe handling of wrong JSON types |

## Original cases and regression results

Each ID maps to a Python method named `test_<ID>`. The baseline column refers to the [archived run](test-run.txt). The last column is from the [expanded run](regression-expanded.txt). G–E characterise the current implementation. V01 tests enforcement of a prompt rule. V02 is a proposed robustness criterion. A passing characterisation test does not endorse the behaviour.

| ID | Setup or stimulus | Expected result | Baseline | After fix |
|---|---|---|---|---|
| E01 | Valid fenced JSON | preserve evidence and send the matching source reference in the prompt. | PASS | PASS |
| E02 | Explicit absence with stray evidence | canonical absence message and no citations. | PASS | PASS |
| E03 | Malformed JSON | current fallback is low confidence, absence message and no evidence. | PASS | PASS |
| E04 | Client missing | configuration error, no evidence and no API call. | PASS | PASS |
| E05 | Simulated timeout | explicit API error with low confidence and no evidence. | PASS | PASS |
| G01 | All five prerequisites present | allow analysis. | PASS | PASS |
| G02 | No uploaded file | block analysis. | PASS | PASS |
| G03 | Empty sentence list | block analysis. | PASS | PASS |
| G04 | No field selected | block analysis. | PASS | PASS |
| G05 | API status pending | block analysis. | PASS | PASS |
| G06 | Retrieval index absent | block analysis. | PASS | PASS |
| P01 | Generate a three-page PDF with blank page 2 | retain original pages 1 and 3, text, IDs and sections. | PASS | PASS |
| P02 | Sentences of 29, 30 and 31 characters | retain only the 31-character sentence. | PASS | PASS |
| R01 | Second sentence ranks first, top_k=1 | K1 maps to S2, page 3 and exact source text. | PASS | PASS |
| R02 | Opposing lexical and vector scores | both hybrid scores approximately 0.50. | PASS | PASS |
| R03 | Both score ranges zero and top_k=20 | two finite zero scores without padding. | PASS | PASS |
| V01 | Invented evidence with valid IDs | reject the unsupported citation. | FAIL | PASS |
| V02 | JSON array in place of object | return a controlled low-confidence result without evidence. | ERROR | PASS |
| V03 | Unknown candidate ID | suppress the answer even when the text is genuine. | New | PASS |
| V04 | Correct candidate but wrong sentence ID | reject the citation. | New | PASS |
| V05 | Mixed genuine and altered evidence | withhold the entire answer. | New | PASS |
| V06 | Two exact source matches | preserve both in order. | New | PASS |
| V07 | Array, null, number, string and boolean roots | controlled review messages. | New | PASS |
| V08 | Blank or non-string answers | controlled review messages. | New | PASS |
| V09 | Invalid evidence containers, entries or ID types | controlled review messages. | New | PASS |
| V10 | Affirmative answer without citations | withhold unsupported claim. | New | PASS |
| V11 | Six citations exceed the prompt limit | reject the response. | New | PASS |
| V12 | Wrong field name or invalid confidence | reject mismatched metadata. | New | PASS |

V03–V12 extend the original suite. Several methods use subtests. Counts refer to test methods. The [first rerun](regression-original.txt) used the original 18 methods with no changes.

## Repeat the run

From the repository root in a clean Python 3.12 environment:

```sh
python -m pip install -r requirements-test.txt
python run_tests.py
```

To reproduce just the evidence defect, run `python -m unittest discover -s tests -k V01 -v`. Substitute V02 for the schema defect. The full runner exits nonzero for failures or errors. Keep the baseline log unchanged when retesting.

## Isolation and limits

The Streamlit page executes on import. The harness uses Python's AST to load selected functions and the actual `can_run` expression from app.py without starting the UI. The PDF is generated in memory with ReportLab and read by pypdf. NumPy computes the real ranking from controlled lexical scores and vectors. The model client returns fixed responses or raises a simulated timeout. No API keys, patient files, live services or model downloads are required.

This scope excludes browser interactions, real embedding and BM25 quality, live model accuracy, export behaviour and clinical validation. If application imports or the guard change, review the loader along with the test cases.
