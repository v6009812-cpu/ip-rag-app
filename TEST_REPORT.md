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
