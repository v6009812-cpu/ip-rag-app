# Medical Device Intended Purpose Extraction

**Tianye Yu · UCL Biomedical Engineering · Final Year Research Project · Oct 2025 – May 2026**

I built a web app that helps reviewers find and check claims about medical devices in research papers. A reviewer can ask who a device is intended for, read the proposed answer and check the sentences behind it before using it in a review.

**167 of 200 survey respondents (83.5%)** said the tool could reduce their literature review workload. The survey measured perceived usefulness. Actual time savings remain an open question.

[Walk through a review](#a-review-in-practice) · [Explore the product decisions](#product-decisions) · [Read the code](app.py) · [See the evaluation plan](#what-i-would-test-next)

## Software verification

The original 18 checks exposed two problems: altered source text could pass through and a JSON array could interrupt extraction. After the fixes, all 18 original checks passed. The expanded offline suite passed 28 of 28 checks using synthetic inputs and simulated model responses. Exact text matching cannot establish whether a citation supports the conclusion.

[Before and after](TEST_REPORT.md) · [Test matrix](TEST_CASES.md) · [Automated tests](tests/test_review.py) · [Latest run](regression-expanded.txt)

## A review in practice

**Who operated the device in the study? Who is supposed to use it in practice?**

Those questions sound almost identical. Imagine a paper says that a nurse operated a monitor during a trial. That tells us who collected the measurements. It leaves open whether a patient could use the monitor at home.

I made **Study Operator** and **Intended Operator** separate fields so a reviewer can investigate that distinction directly.

| Step | What the reviewer does | What to look for in this example |
| --- | --- | --- |
| 1 · Scope | Upload a research PDF and select both operator fields. | Keep the comparison focused on one question. |
| 2 · Answer | Read the proposed answer for each field. | If both answers say “nurse”, check whether the paper supports both claims. |
| 3 · Evidence | Read the full sentences cited for each answer. | A description of trial procedures alone cannot establish intended use. |
| 4 · Candidates | Check the ranked results and their page and section references. | Go back to the paper if the evidence is incomplete. |
| 5 · Export | Download the structured results as JSON. | Flag unsupported claims separately before reusing the results. |

*Illustrative walkthrough. The example is fictional and does not represent a measured test result.*

## How I investigated user needs

I recruited feedback through Reddit, the UCL MedTech community and my WeChat network. I also approached colleagues of my project supervisor for interviews. I wrote the application code and designed the feedback questionnaire.

The question behind the project was whether people could spend less time searching a paper while retaining control over what went into their review. The survey gave me a reason to test that idea further. It could not tell me whether reviewers would catch a plausible but unsupported answer under time pressure.

## Product decisions

| Reviewer need | What I built | Trade-off |
| --- | --- | --- |
| Find one detail without reading a full summary | [Eight independently selectable fields](app.py#L257-L295) | A fixed set makes comparisons easier but limits the questions people can ask. |
| Check a claim without losing its context | [Separate Answer, Evidence and Candidates views](app.py#L501-L540) | The first view stays concise, but users can skip the evidence. I would test showing the first citation beside the answer. |
| Find both exact device names and paraphrased descriptions | [A ranking method combining keyword and semantic search](app.py#L311-L338) | Equal weighting is a starting point. Device names and clinical purposes may benefit from different weights. |
| Reuse findings across reviews | [Structured JSON export](app.py#L550-L590) | JSON suits downstream analysis. A spreadsheet export may be more practical for reviewers working manually. |

<details>
<summary>All eight fields in the current build</summary>

- **Device** — Device Identity, Measured Variable, Operating Principle
- **People** — Study Operator, Intended Operator, Target Population
- **Clinical use** — Clinical Purpose, Clinical Benefit

</details>

## What I would test next

I would compare manual review with assisted review using matched papers, alternating which workflow each participant tries first. An independent reviewer would check each answer against the original paper.

| Question | Measure | How it would guide the next release |
| --- | --- | --- |
| Does the tool save time on correct work? | Median time per correctly verified field, including source checks | If searching is faster but verification takes longer, simplify the evidence view first. |
| Do reviewers accept unsupported claims? | Share of accepted answers lacking support in the paper | If this rises, prioritise visible citations and clearer uncertainty cues before expanding the field list. |
| Where do users get stuck? | Completion rates from upload to first answer, evidence viewed and export, paired with short interviews | Check whether users who skip export have already found what they need before treating it as abandonment. |

These are proposed tests. The current repository does not report live usage metrics.

## Implementation and limitations

The Streamlit app splits a PDF into sentences and retains page and section references. For each selected field it combines normalised BM25 and embedding scores with equal weights. It sends candidate text to GPT-4o-mini through the OpenAI API and presents the structured response for review.

A relevant sentence can still be insufficient evidence. The displayed confidence value should not be treated as a calibrated probability. Reviewers should verify claims in the original paper before relying on them.

**Data handling** — Use only documents you are authorised to share with an external AI service. For a demonstration, choose a public paper without confidential or identifiable patient information.
