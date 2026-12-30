# Regression report · evidence extraction

**30 December 2026** · Both baseline defects passed retest. The original 18 tests were run before adding 10 more checks. The two post-fix runs overlap and must not be added together.

| Run | Executed | Passed | Failures | Errors | Skipped | Exit |
|---|---:|---:|---:|---:|---:|---:|
| [Original baseline](test-run.txt) | 18 | 16 | 1 | 1 | 0 | 1 |
| [Same tests after fixes](regression-original.txt) | 18 | 18 | 0 | 0 | 0 | 0 |
| [Expanded suite](regression-expanded.txt) | 28 | 28 | 0 | 0 | 0 | 0 |

[Case-by-case comparison](TEST_CASES.md) · [Original report at baseline commit](https://github.com/v6009812-cpu/ip-rag-app/blob/5ebc582875cadd6f5883c3897b0b01dcd6cb747c/TEST_REPORT.md)

## Defect disposition

| ID | Before | Change and retest |
|---|---|---|
| V01 | An invented quote with genuine IDs passed through. | Match each candidate ID, sentence ID and exact text to the current ranking. Withhold the entire answer if any citation fails. V01 passed. V03–V06 also check mismatches, mixed evidence and valid pairs. |
| V02 | A JSON array raised AttributeError. | Validate the root and field types before accessing them. Unexpected structures now produce a low-confidence review message and empty citations. V02 and V07–V12 passed. |

The app also uses evidence presence for the export flag and result icon. These presentation changes were not exercised by the component suite.

## Reproduction and limits

Run `python run_tests.py` after installing [test dependencies](requirements-test.txt). To repeat the original-only run, use the [unchanged test file](https://github.com/v6009812-cpu/ip-rag-app/blob/5ebc582875cadd6f5883c3897b0b01dcd6cb747c/tests/test_review.py) with the fixed app. Both post-fix runs used app.py Git blob `b108a7f2f31fc3c119848f404b45bd8890497a2d`, macOS and Python 3.12.16. See logs for timestamps and versions.

The offline suite checks exact citation identity, not whether a genuine sentence logically supports an answer. Malformed JSON still uses the existing absence fallback (E03). Real API calls, browser flows, clinical effectiveness and CT systems remain outside scope.

---

## Archived baseline report (pre-fix, unchanged below)

# Verification report · evidence extraction

**Decision: two open defects.** The baseline does not meet the proposed evidence-integrity and response-handling criteria. The checks reproduced both issues without an external API call.

| Executed | Passed | Assertion failures | Unhandled errors | Skipped |
|---:|---:|---:|---:|---:|
| 18 | 16 | 1 | 1 | 0 |

[Case matrix](TEST_CASES.md) · [Runner output and tracebacks](test-run.txt) · [Test code](tests/test_review.py)

**Baseline:** [app.py at 5c99bbb](https://github.com/v6009812-cpu/ip-rag-app/blob/5c99bbb54fb2e46a4bba4ace9016dbd9db480c92/app.py). The local Git blob matched the repository copy (`da805dc4f701ed0cf73cf60f14a67de65f91010c`).

**Run:** 30 December 2026, 15:16 UTC, macOS, Python 3.12.16. Command: `python run_tests.py` (local Python interpreter). Exit code 1. The archived output uses relative project paths for privacy. Dependency versions are in the log and [test requirements](requirements-test.txt).

## V01 · A citation can contain text absent from its source

**Priority: high for review integrity.** In the synthetic fixture K1 maps to S2 on page 3, whose text is “Results showed a stable reading during the study.” Return the same IDs with “Invented text.” as the quoted sentence. The extraction function returned that altered evidence unchanged. The assertion expected an empty evidence list.

A reviewer could mistake generated wording for a quotation. The prompt requests verbatim evidence, but the application does not independently enforce that rule. This test injects a response and does not estimate how frequently a live model would produce it.

**Proposed fix and retest:** Resolve each candidate ID against the ranked results, require the matching sentence ID and exact source text, and flag unverified answers for review. Retest V01 and E01 together. Add mismatched ID and mixed valid/invalid evidence cases.

## V02 · An array bypasses JSON syntax checks

**Priority: high for reliability.** Return `[]` instead of the expected object. JSON decoding succeeds, then `data.get` raises `AttributeError` in app.py at line 431. No controlled result is returned for that field.

**Proposed fix and retest:** Validate the object and field types before reading values. Return a distinct response-format error with low confidence and no evidence. Repeat with an array, null, a scalar and a non-string answer.

## Review note

E03 passes because malformed JSON currently produces the same answer text as missing evidence. A parsing failure and an absence of evidence have different meanings for a reviewer. A future change should distinguish them and update the expected outcome.

These are offline component results for a research prototype. They provide no measure of clinical accuracy, CT performance, code coverage or regulatory compliance. No production behaviour was changed.
