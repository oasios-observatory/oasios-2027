---
document: Connector Terms-of-Service Review Checklist
version: 0.2.0
last_reviewed: 2026-12-09
applies_to: 0.2.x
---

# Connector Terms-of-Service Review Checklist

**Status:** All four sources below remain `CONDITIONAL` and **`reviewed=false`** (`review_date=null`, `reviewer=null`) in `config/source_registry.json`, `config/sources.yaml`, and `source_registry` until a human reviewer completes and signs off on each checklist item.

---

## 1. `github`
- **Terms URL:** `https://docs.github.com/en/site-policy/github-terms/github-terms-of-service`
- **API / Acceptable Use URL:** `https://docs.github.com/en/site-policy/acceptable-use-policies/github-acceptable-use-policies`
- **License / Data Scope:** `GitHub-Public-API` — public repository metadata only (`metadata_allowed=true`, `full_text_allowed=false`).
- **Rate Limits:** Unauthenticated REST API (`60 req/hr`) / authenticated (`5,000 req/hr`); registry pacing set to `1.0s` (`rate_limit_seconds=1.0`).
- **ML-Use & Scraping Clauses to Verify:**
  - [ ] Confirm whether automated metadata aggregation for academic/research scenario modeling complies with GitHub Terms Section H (API Terms) and Acceptable Use Policies (no bulk scraping of user PII or private content).
  - [ ] Confirm no redistribution of repository code/README full text (metadata-only compliance).
- **Attribution:** `"GitHub Public Repository Metadata."`
- **Sign-off:** `reviewer = ____________`, `review_date = ____________`

---

## 2. `huggingface`
- **Terms URL:** `https://huggingface.co/terms-of-service`
- **Content / Hub API Policy:** `https://huggingface.co/content-guidelines`
- **License / Data Scope:** `HuggingFace-API-Terms` — public model & dataset Hub metadata only (`metadata_allowed=true`, `full_text_allowed=false`).
- **Rate Limits:** Registry pacing set to `1.0s` (`rate_limit_seconds=1.0`); honor `Retry-After` / `429` responses.
- **ML-Use & Scraping Clauses to Verify:**
  - [ ] Confirm Hub API metadata collection for research signal tracking is permitted under Hugging Face Terms of Service (automated access / scraping restrictions).
  - [ ] Confirm per-model/dataset license metadata is respected and no gated/restricted model cards are bypassed.
- **Attribution:** `"Hugging Face Hub Public Model & Dataset Metadata."`
- **Sign-off:** `reviewer = ____________`, `review_date = ____________`

---

## 3. `tech_feed`
- **Terms URL:** Per-feed publisher Terms of Service (see `config/feeds.json` / `FeedConnector` catalog).
- **License / Data Scope:** `Mixed-Publisher-RSS` — feed headline, link, publication date, and short RSS summary only (`metadata_allowed=true`, `full_text_allowed=false`, truncated to 320 chars in `credibility.py`).
- **Rate Limits:** Registry pacing set to `2.0s` (`rate_limit_seconds=2.0`); `robots.txt` enforced by `FeedConnector`.
- **ML-Use & Scraping Clauses to Verify:**
  - [ ] Audit each enabled feed URL in `config/feeds.json` for TDM / AI / automated-ingestion opt-outs (`robots.txt`, `tdmrep.json`, publisher ToS).
  - [ ] Confirm headlines/metadata-only snippets remain within fair-dealing/citation bounds and link back to canonical publisher URLs.
- **Attribution:** `"Technical and AI industry RSS feeds (requires per-feed terms review)."`
- **Sign-off:** `reviewer = ____________`, `review_date = ____________`

---

## 4. `policy_feed`
- **Terms URL:** Per-feed publisher / institutional Terms of Service (see `config/feeds.json`).
- **License / Data Scope:** `Mixed-Policy-RSS` — policy & governance feed metadata only (`metadata_allowed=true`, `full_text_allowed=false`).
- **Rate Limits:** Registry pacing set to `2.0s` (`rate_limit_seconds=2.0`); `robots.txt` enforced by `FeedConnector`.
- **ML-Use & Scraping Clauses to Verify:**
  - [ ] Audit each policy/governance feed URL in `config/feeds.json` for public-domain / open-license vs. copyrighted commentary status.
  - [ ] Confirm no paywalled or restricted policy briefs are scraped beyond public RSS metadata.
- **Attribution:** `"AI policy and governance feeds (requires per-feed terms review)."`
- **Sign-off:** `reviewer = ____________`, `review_date = ____________`
