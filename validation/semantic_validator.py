"""
OASIOS — Semantic Validator
============================================================

Deterministic semantic-quality checks on generated scenario text. These
target failure modes typical of small local models: placeholder text,
refusals, formatting leakage, degenerate repetition, script drift,
copy-pasted sections, and prompt echo (parameter assignments or
snake_case identifiers pasted into prose).

No LLM call is made. LLM-assisted assessment is intentionally not
implemented: on CPU-only hardware it would add minutes per scenario.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Iterable, Optional

from validation.results import (
    SEVERITY_WARNING,
    STAGE_SEMANTIC,
    ValidationIssue,
    ValidatorResult,
)

_FLAGS = re.IGNORECASE

PLACEHOLDER_PATTERNS = [
    re.compile(r"lorem ipsum", _FLAGS),
    re.compile(r"\b(todo|tbd|fixme)\b", _FLAGS),
    re.compile(r"\b(placeholder|insert (text|here)|your text here|example text)\b", _FLAGS),
    re.compile(r"^\s*(string|text|n/?a|none|null|\.\.\.|…)\s*$", _FLAGS),
    re.compile(r"\[[^\]]*\b(insert|describe|fill|your)\b[^\]]*\]", _FLAGS),
]

REFUSAL_PATTERNS = [
    re.compile(r"\bas an ai\b", _FLAGS),
    re.compile(r"\bas a (large )?language model\b", _FLAGS),
    re.compile(r"\bi (cannot|can't|can not|am unable to|am not able to)\b", _FLAGS),
    re.compile(r"\bi'?m sorry\b", _FLAGS),
    re.compile(r"^\s*sorry\b", _FLAGS),
]

ARTIFACT_PATTERNS = [
    re.compile(r"```"),
    re.compile(r"^\s*\{"),
    re.compile(r'"\w+"\s*:'),
]

REPETITION_PATTERN = re.compile(r"\b(\w+)(?:\s+\1\b){3,}", _FLAGS)

# Prompt echo: "snake_case_name=value" assignments and snake_case identifiers
# copied from the parameter block or regime tags into narrative text.
# Plain-word statements such as "(actor count = 1)" are ordinary prose and
# are deliberately not matched.
ASSIGNMENT_PATTERN = re.compile(
    r"\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\s*=\s*[-\w.\"']+"
)
IDENTIFIER_PATTERN = re.compile(r"\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b")

# Several decimals in one field suggests the text recites parameter values.
DECIMAL_PATTERN = re.compile(r"\b\d+\.\d+\b")
RECITAL_DECIMAL_THRESHOLD = 3

TAG_FORMAT = re.compile(r"^[a-z][a-z0-9_]*$")

_WORD = re.compile(r"\b\w+\b")


def _words(text: str) -> list[str]:
    return _WORD.findall(text.lower())


def _word_count(text: str) -> int:
    """Whitespace-separated tokens that contain at least one letter."""
    return sum(1 for token in text.split() if any(ch.isalpha() for ch in token))


def _non_latin_letters(text: str) -> int:
    count = 0
    for ch in text:
        if ch.isalpha():
            try:
                if not unicodedata.name(ch).startswith("LATIN"):
                    count += 1
            except ValueError:
                continue
    return count


class SemanticValidator:
    """Deterministic semantic validation."""

    STAGE = STAGE_SEMANTIC

    def __init__(
        self,
        min_section_words: int = 5,
        min_summary_words: int = 8,
        duplicate_similarity_threshold: float = 0.8,
        require_latin_script: bool = True,
    ) -> None:
        if min_section_words < 0 or min_summary_words < 0:
            raise ValueError("Minimum word counts cannot be negative.")
        if not 0.0 < duplicate_similarity_threshold <= 1.0:
            raise ValueError("duplicate_similarity_threshold must be in (0, 1].")

        self.min_section_words = min_section_words
        self.min_summary_words = min_summary_words
        self.duplicate_similarity_threshold = duplicate_similarity_threshold
        self.require_latin_script = require_latin_script

    # ------------------------------------------------------------------

    @staticmethod
    def _texts(payload: dict[str, Any]) -> list[tuple[str, str]]:
        texts: list[tuple[str, str]] = []

        for key in ("title", "executive_summary"):
            value = payload.get(key)
            if isinstance(value, str):
                texts.append((key, value))

        for group in ("narrative_arcs", "implications"):
            section = payload.get(group)
            if isinstance(section, dict):
                for key, value in section.items():
                    if isinstance(value, str):
                        texts.append((f"{group}.{key}", value))

        wildcards = payload.get("wildcards")
        if isinstance(wildcards, list):
            for index, value in enumerate(wildcards):
                if isinstance(value, str):
                    texts.append((f"wildcards[{index}]", value))

        return texts

    # ------------------------------------------------------------------

    def validate(
        self,
        scenario: Any,
        *,
        parameters: Optional[dict[str, Any]] = None,
        metadata: Optional[dict[str, Any]] = None,
    ) -> ValidatorResult:
        issues: list[ValidationIssue] = []

        if isinstance(scenario, dict):
            texts = self._texts(scenario)
            for path, text in texts:
                issues.extend(self._check_text(path, text))
            issues.extend(self._check_lengths(texts))
            issues.extend(self._check_duplicates(scenario, texts))
            issues.extend(self._check_lists(scenario))

        return ValidatorResult(
            stage=self.STAGE,
            validator_name=type(self).__name__,
            issues=issues,
        )

    # ------------------------------------------------------------------

    def _check_text(self, path: str, text: str) -> Iterable[ValidationIssue]:
        for pattern in PLACEHOLDER_PATTERNS:
            if pattern.search(text):
                yield ValidationIssue(
                    "PLACEHOLDER_TEXT", "Contains placeholder text.", path
                )
                break

        for pattern in REFUSAL_PATTERNS:
            if pattern.search(text):
                yield ValidationIssue(
                    "MODEL_META_TEXT",
                    "Contains model refusal or self-reference text.",
                    path,
                )
                break

        for pattern in ARTIFACT_PATTERNS:
            if pattern.search(text):
                yield ValidationIssue(
                    "FORMATTING_ARTIFACT",
                    "Contains Markdown or JSON formatting remnants.",
                    path,
                )
                break

        assignment = ASSIGNMENT_PATTERN.search(text)
        if assignment:
            yield ValidationIssue(
                "PARAMETER_DUMP",
                f"Contains key=value text ({assignment.group(0)!r}) copied "
                "from the input; write descriptive prose instead.",
                path,
            )
        else:
            identifier = IDENTIFIER_PATTERN.search(text)
            if identifier:
                yield ValidationIssue(
                    "IDENTIFIER_LEAK",
                    f"Contains the identifier {identifier.group(0)!r}; "
                    "describe it in plain English instead.",
                    path,
                )

        decimals = DECIMAL_PATTERN.findall(text)
        if len(decimals) >= RECITAL_DECIMAL_THRESHOLD:
            yield ValidationIssue(
                "PARAMETER_RECITAL",
                f"Contains {len(decimals)} decimal numbers; the text may "
                "recite parameter values instead of narrating.",
                path,
                severity=SEVERITY_WARNING,
            )

        if REPETITION_PATTERN.search(text):
            yield ValidationIssue(
                "REPETITION_LOOP",
                "Contains a word repeated four or more times in a row.",
                path,
            )

        if self.require_latin_script and _non_latin_letters(text) >= 3:
            yield ValidationIssue(
                "UNEXPECTED_SCRIPT",
                "Contains non-Latin script; expected English text.",
                path,
            )

        sentences = [
            " ".join(_words(s))
            for s in re.split(r"[.!?]+", text)
            if len(_words(s)) >= 4
        ]
        if len(sentences) != len(set(sentences)):
            yield ValidationIssue(
                "REPEATED_SENTENCE",
                "Contains a repeated sentence.",
                path,
                severity=SEVERITY_WARNING,
            )

    def _check_lengths(
        self, texts: list[tuple[str, str]]
    ) -> Iterable[ValidationIssue]:
        for path, text in texts:
            count = _word_count(text)

            if path == "executive_summary":
                minimum = self.min_summary_words
            elif path.startswith(("narrative_arcs.", "implications.")):
                minimum = self.min_section_words
            else:
                continue

            if count < minimum:
                yield ValidationIssue(
                    "LOW_WORD_COUNT",
                    f"Has {count} words; write at least {minimum} words "
                    "of complete English sentences.",
                    path,
                )

    def _check_duplicates(
        self, scenario: dict[str, Any], texts: list[tuple[str, str]]
    ) -> Iterable[ValidationIssue]:
        title = scenario.get("title")
        summary = scenario.get("executive_summary")
        if (
            isinstance(title, str)
            and isinstance(summary, str)
            and " ".join(_words(title)) == " ".join(_words(summary))
        ):
            yield ValidationIssue(
                "TITLE_SUMMARY_IDENTICAL",
                "Title and executive summary are identical.",
                "title",
            )

        sections = [
            (path, set(_words(text)))
            for path, text in texts
            if path.startswith(("narrative_arcs.", "implications."))
        ]
        for i in range(len(sections)):
            for j in range(i + 1, len(sections)):
                path_a, words_a = sections[i]
                path_b, words_b = sections[j]
                if len(words_a) < 3 or len(words_b) < 3:
                    continue
                similarity = len(words_a & words_b) / len(words_a | words_b)
                if similarity >= self.duplicate_similarity_threshold:
                    yield ValidationIssue(
                        "DUPLICATE_CONTENT",
                        f"Nearly identical to {path_b} "
                        f"(similarity {similarity:.2f}).",
                        path_a,
                    )

    @staticmethod
    def _check_lists(scenario: dict[str, Any]) -> Iterable[ValidationIssue]:
        for key in ("wildcards", "regime_tags"):
            values = scenario.get(key)
            if not isinstance(values, list):
                continue

            normalized = [
                v.strip().casefold() for v in values if isinstance(v, str)
            ]
            if len(normalized) != len(set(normalized)):
                yield ValidationIssue(
                    "DUPLICATE_ITEM", "Contains duplicate entries.", key
                )

        tags = scenario.get("regime_tags")
        if isinstance(tags, list):
            for index, tag in enumerate(tags):
                if isinstance(tag, str) and not TAG_FORMAT.match(tag):
                    yield ValidationIssue(
                        "TAG_FORMAT",
                        f"Tag {tag!r} is not lowercase snake_case.",
                        f"regime_tags[{index}]",
                        severity=SEVERITY_WARNING,
                    )
