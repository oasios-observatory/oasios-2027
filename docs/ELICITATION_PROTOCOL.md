---
document: OASIOS Expert Elicitation and Delphi Protocol
version: 0.2.0
last_reviewed: 2026-12-09
applies_to: 0.2.x
---

# OASIOS Expert Elicitation and Delphi Protocol

This protocol governs how OASIOS conducts structured, anonymous, multi-round expert elicitations on registered claims and scenario archetypes while preserving respondent independence and disagreement.

---

## 1. Panel Composition and Pseudonymity

- Every panelist is registered in `panel_members` with a **pseudonymous ID** (e.g., `expert_01`, `llm_gemma_a`), never a real name or contact address.
- Each member is explicitly typed as `human` or `llm`.
- Any `llm` panelist **must** record both `model_family` (e.g., `gemma`, `qwen`, `llama`, `claude`, `gpt`) and `model_digest`.
- **No email or network calls:** All elicitation entry, round feedback, and export happen locally via CLI or the local Streamlit page.

---

## 2. Question Wording Guidelines

Every question in `elicitation_questions` is linked to a registered `claim_id` or `archetype_id` and must satisfy:

1. **Unambiguous event or quantity:** State the exact indicator, threshold, or scenario condition, and the target date.
2. **Response format:** Ask for either a point probability $p \in [0, 1]$ or a bounded interval $[\text{low}, \text{high}] \subseteq [0, 1]$ (or both), accompanied by a concise written rationale.
3. **Neutral framing:** Avoid leading language, anchoring on a prior consensus, or implying an expected direction.

---

## 3. Round Structure (Delphi Iterations)

1. **Round 1 (Independent Initial Judgments):**
   - Panelists submit judgments independently without seeing other panelists' responses.
   - Responses are **append-only** (`responses` cannot be edited or deleted after submission).
2. **Feedback & Aggregation:**
   - Once a round has at least `3` respondents, OASIOS computes and displays the **median**, **interquartile range (IQR)**, **full spread (`min`, `max`)**, and **anonymized rationales** (`Respondent #1`, `Respondent #2`, ...).
   - A single mean is never reported without median, IQR, and full spread.
   - If fewer than `3` respondents have submitted, aggregation is refused (`insufficient respondents`).
3. **Round 2+ (Revisions):**
   - A panelist who wishes to revise their judgment or rationale submits in a **new round** (`round_number = 2, 3, ...`). Earlier round submissions remain intact for auditability.

---

## 4. Independence and Human / LLM Separation

- **Human and LLM responses are always reported separately** (`human_summary`, `llm_summary`) as well as combined (`combined_summary`), with explicit `n` for each.
- **Model-family independence tracking:** LLM panelists sharing the same `model_family` are **not independent**. When multiple LLM panelists belong to the same family, the report flags this explicitly.
- **No independent confirmation from LLMs:** LLM panelists are never treated as independent corroboration of human judgments or of one another.
