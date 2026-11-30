import re
import unicodedata


SECTION_ORDER = [
    "abstract",
    "introduction",
    "literature_review",
    "methodology",
    "results",
    "discussion",
    "conclusion",
    "limitations",
    "references",
]

SECTION_ALIASES = {
    "abstract": {
        "abstract",
    },
    "introduction": {
        "introduction",
        "intro",
        "background and introduction",
        "motivation and introduction",
    },
    "literature_review": {
        "literature review",
        "review of literature",
        "related literature",
        "related work",
        "prior work",
        "state of the art",
        "background and related work",
    },
    "methodology": {
        "methodology",
        "method",
        "methods",
        "materials and methods",
        "methodological approach",
        "research design",
        "experimental design",
        "study design",
    },
    "results": {
        "results",
        "findings",
        "experimental results",
        "results and evaluation",
        "outcomes",
    },
    "discussion": {
        "discussion",
        "general discussion",
        "discussion of results",
        "interpretation of results",
        "interpretation of findings",
    },
    "conclusion": {
        "conclusion",
        "conclusions",
        "concluding remarks",
        "final remarks",
        "conclusions and recommendations",
        "conclusion and future work",
    },
    "limitations": {
        "limitations",
        "study limitations",
        "limitations of the study",
        "limitations and future work",
    },
    "references": {
        "references",
        "bibliography",
        "works cited",
        "literature cited",
        "reference list",
    },
}

# These headings describe more than one requested section. Keep their content
# together instead of copying it into multiple canonical sections.
COMBINED_HEADING_ALIASES = {
    "results and discussion": ["results", "discussion"],
    "discussion and results": ["discussion", "results"],
    "findings and discussion": ["results", "discussion"],
}

# Some standalone headings can reasonably mean different things across papers.
AMBIGUOUS_HEADING_ALIASES = {
    "background": ["introduction", "literature_review"],
    "evaluation": ["results"],
}

NUMBERED_HEADING = re.compile(
    r"^\s*(\(\d+(?:\.\d+)*\)|\d+(?:\.\d+)*[.)]?)\s+"
)
WORD_PATTERN = re.compile(r"[\w'-]+", re.UNICODE)
SENTENCE_ENDING = re.compile(r"[.!?][\"'’)]?$")
TITLE_METADATA_TERMS = (
    "university",
    "department",
    "faculty",
    "school of",
    "institute",
    "college",
    "laboratory",
    "laboratories",
    "proceedings",
    "conference",
    "symposium",
    "workshop",
    "annual meeting",
    "journal of",
    "association",
    "society",
    "presented at",
    "submitted to",
    "doi:",
    "orcid",
)


def _remove_heading_number(line: str) -> tuple[str, int | None]:
    """Return the heading text and its numbering depth, if it has a number."""
    match = NUMBERED_HEADING.match(line)
    if not match:
        return line, None

    number = match.group(1).strip("().")
    depth = len(number.split("."))
    return line[match.end():], depth


def _normalize_heading(line: str) -> tuple[str, int | None]:
    """Normalize a whole heading line for exact alias matching."""
    line_without_number, numbering_depth = _remove_heading_number(line)
    normalized = unicodedata.normalize("NFKC", line_without_number)
    normalized = normalized.casefold().replace("&", " and ")
    normalized = re.sub(r"\s+", " ", normalized)
    normalized = normalized.strip(" \t:;,.–—-()[]")
    return normalized, numbering_depth


def _make_line_records(pages: list[dict]) -> list[dict]:
    """Flatten pages into lines while retaining exact text and page-local lines."""
    records = []
    for page in pages:
        page_number = page["page_number"]
        page_text = page["text"]
        for line_number, source_line in enumerate(
            page_text.splitlines(keepends=True), start=1
        ):
            line_text = source_line.rstrip("\r\n")
            records.append(
                {
                    "page_number": page_number,
                    "line_number": line_number,
                    "text": line_text,
                    "source_text": source_line,
                    "document_index": len(records),
                }
            )
    return records


def _validate_pages(pages: list[dict]) -> None:
    """Validate the page records before reading their text."""
    if not isinstance(pages, list):
        raise ValueError("pages must be a list of dictionaries.")

    seen_page_numbers = set()
    for page_index, page in enumerate(pages, start=1):
        if not isinstance(page, dict):
            raise ValueError(f"Page entry {page_index} must be a dictionary.")
        page_number = page.get("page_number")
        if isinstance(page_number, bool) or not isinstance(page_number, int) or page_number < 1:
            raise ValueError(f"Page entry {page_index} must have a positive integer page_number.")
        if page_number in seen_page_numbers:
            raise ValueError(f"Duplicate page_number: {page_number}")
        seen_page_numbers.add(page_number)
        if not isinstance(page.get("text"), str):
            raise ValueError(f"Page {page_number} must have text as a string.")


def _classify_heading(line: str) -> dict | None:
    """Classify a standalone main-section heading, if it is recognized."""
    normalized, numbering_depth = _normalize_heading(line)

    # Numbered subsections remain ordinary content inside their parent section.
    if numbering_depth is not None and numbering_depth > 1:
        return None

    for section_name, aliases in SECTION_ALIASES.items():
        if normalized in aliases:
            return {
                "kind": "section",
                "section": section_name,
                "confidence": "high" if normalized == section_name.replace("_", " ") else "medium",
                "reason": "standalone heading matches a known section alias",
                "numbering_depth": numbering_depth,
            }

    if normalized in COMBINED_HEADING_ALIASES:
        return {
            "kind": "combined",
            "possible_sections": COMBINED_HEADING_ALIASES[normalized],
            "confidence": "high",
            "reason": "standalone heading names multiple paper sections",
            "numbering_depth": numbering_depth,
        }

    if normalized in AMBIGUOUS_HEADING_ALIASES:
        return {
            "kind": "uncertain",
            "possible_sections": AMBIGUOUS_HEADING_ALIASES[normalized],
            "reason": "heading can refer to more than one section type",
        }

    # Keep unknown numbered top-level headings visible for review, but do not
    # let them split content into a guessed section.
    if numbering_depth == 1 and normalized and len(WORD_PATTERN.findall(normalized)) <= 12:
        return {
            "kind": "uncertain",
            "possible_sections": [],
            "reason": "unrecognized numbered main-heading candidate",
        }

    return None


def _find_heading_candidates(records: list[dict]) -> tuple[list[dict], list[dict]]:
    """Collect confident boundaries separately from review-only candidates."""
    boundaries = []
    uncertain_candidates = []

    for record_index, record in enumerate(records):
        if not record["text"].strip():
            continue

        classification = _classify_heading(record["text"].strip())
        if classification is None:
            continue

        if (
            classification.get("numbering_depth") == 1
            and classification.get("kind") in {"section", "combined"}
        ):
            previous_line_is_blank = (
                record_index > 0
                and records[record_index - 1]["page_number"] == record["page_number"]
                and not records[record_index - 1]["text"].strip()
            )
            next_line_is_blank = (
                record_index + 1 < len(records)
                and records[record_index + 1]["page_number"] == record["page_number"]
                and not records[record_index + 1]["text"].strip()
            )
            if not (previous_line_is_blank and next_line_is_blank):
                classification = {
                    "kind": "uncertain",
                    "possible_sections": (
                        [classification["section"]]
                        if classification["kind"] == "section"
                        else classification["possible_sections"]
                    ),
                    "reason": "numbered heading lacks blank lines on both sides",
                }
            else:
                classification = {**classification, "confidence": "medium"}

        classification.pop("numbering_depth", None)

        candidate = {
            "heading": record["text"],
            "source_text": record["source_text"],
            "page_number": record["page_number"],
            "line_number": record["line_number"],
            "document_index": record["document_index"],
            **classification,
        }
        if classification["kind"] == "uncertain":
            uncertain_candidates.append(
                {
                    "heading": candidate["heading"],
                    "page_number": candidate["page_number"],
                    "line_number": candidate["line_number"],
                    "possible_sections": candidate["possible_sections"],
                    "confidence": "low",
                    "reason": candidate["reason"],
                }
            )
        else:
            boundaries.append(candidate)

    return boundaries, uncertain_candidates


def _looks_like_title_metadata(text: str) -> bool:
    """Reject common affiliation, author-list, and publication metadata lines."""
    normalized = text.casefold()
    return (
        "@" in normalized
        or "," in normalized
        or bool(re.search(r"\b(?:ph\.?d\.?|m\.?s\.?|b\.?s\.?|orcid)\b", normalized))
        or any(term in normalized for term in TITLE_METADATA_TERMS)
    )


def _find_title_candidate(records: list[dict], boundaries: list[dict]) -> tuple[dict, int | None]:
    """Return one uncertain title candidate, or multiple candidates for review."""
    first_boundary_index = min(
        (candidate["document_index"] for candidate in boundaries),
        default=len(records),
    )
    opening_lines = [
        record
        for record in records[:first_boundary_index]
        if record["page_number"] == 1 and record["text"].strip()
    ][:8]

    plausible_candidates = []
    for record in opening_lines:
        text = record["text"].strip()
        if NUMBERED_HEADING.match(text) or _looks_like_title_metadata(text):
            continue

        word_count = len(WORD_PATTERN.findall(text))
        if 3 <= word_count <= 24 and len(text) <= 220 and not SENTENCE_ENDING.search(text):
            plausible_candidates.append(
                {
                    "text": record["text"],
                    "page_number": record["page_number"],
                    "line_number": record["line_number"],
                    "document_index": record["document_index"],
                    "source_text": record["source_text"],
                }
            )

    if len(plausible_candidates) == 1:
        candidate = plausible_candidates[0]
        return (
            {
                "text": candidate["text"],
                "source_text": candidate["source_text"],
                "start_page": candidate["page_number"],
                "end_page": candidate["page_number"],
                "start_line": candidate["line_number"],
                "end_line": candidate["line_number"],
                "confidence": "low",
                "status": "uncertain",
                "candidates": [],
                "detected_by": "rules",
            },
            candidate["document_index"],
        )

    if plausible_candidates:
        return (
            {
                "text": None,
                "source_text": None,
                "start_page": None,
                "end_page": None,
                "start_line": None,
                "end_line": None,
                "confidence": "low",
                "status": "uncertain",
                "candidates": [
                    {key: candidate[key] for key in ("text", "page_number", "line_number")}
                    for candidate in plausible_candidates
                ],
                "detected_by": "rules",
            },
            None,
        )

    return (
        {
            "text": None,
            "source_text": None,
            "start_page": None,
            "end_page": None,
            "start_line": None,
            "end_line": None,
            "confidence": "none",
            "status": "missing",
            "candidates": [],
            "detected_by": None,
        },
        None,
    )


def _make_content_record(records: list[dict]) -> dict:
    """Assemble exact content plus exact per-page fragments and source positions."""
    content_by_page = []
    for record in records:
        if not content_by_page or content_by_page[-1]["page_number"] != record["page_number"]:
            content_by_page.append(
                {
                    "page_number": record["page_number"],
                    "start_line": record["line_number"],
                    "end_line": record["line_number"],
                    "text": "",
                }
            )
        content_by_page[-1]["text"] += record["source_text"]
        content_by_page[-1]["end_line"] = record["line_number"]

    page_fragments = [page["text"] for page in content_by_page]
    return {
        "content": "\n\n--- Page boundary ---\n\n".join(page_fragments),
        "content_by_page": content_by_page,
        "start_page": records[0]["page_number"] if records else None,
        "end_page": records[-1]["page_number"] if records else None,
        "start_line": records[0]["line_number"] if records else None,
        "end_line": records[-1]["line_number"] if records else None,
    }


def _make_occurrence(heading: dict, content_records: list[dict], order: int) -> dict:
    """Create one section occurrence, with its heading and content positions."""
    content_record = _make_content_record(content_records)
    if not content_records:
        content_record.update(
            {
                "start_page": heading["page_number"],
                "end_page": heading["page_number"],
                "start_line": heading["line_number"],
                "end_line": heading["line_number"],
            }
        )

    return {
        "heading": heading["heading"],
        "heading_source_text": heading.get("source_text", heading["heading"]),
        **content_record,
        "start_page": heading["page_number"],
        "start_line": heading["line_number"],
        "confidence": heading["confidence"],
        "detected_by": "rules",
        "order": order,
    }


def _build_unclassified_segments(
    records: list[dict], first_boundary_index: int, title_index: int | None
) -> list[dict]:
    """Retain all text before the first confident section heading."""
    leading_records = [
        record
        for record in records[:first_boundary_index]
        if record["document_index"] != title_index
    ]
    if not leading_records:
        return []
    return [{"reason": "text before the first confidently detected section", **_make_content_record(leading_records)}]


def detect_research_structure(pages: list[dict]) -> dict:
    """Detect research-paper sections from cleaned, page-level text records."""
    _validate_pages(pages)
    records = _make_line_records(pages)
    boundaries, uncertain_candidates = _find_heading_candidates(records)
    title, title_index = _find_title_candidate(records, boundaries)

    sections = {
        section_name: {
            "status": "missing",
            "occurrences": [],
            "combined_references": [],
        }
        for section_name in SECTION_ORDER
    }
    combined_sections = []
    section_order = []
    order_notes = []
    last_section_rank = -1

    for order, heading in enumerate(boundaries, start=1):
        next_index = (
            boundaries[order]["document_index"]
            if order < len(boundaries)
            else len(records)
        )
        content_records = records[heading["document_index"] + 1:next_index]

        if heading["kind"] == "section":
            section_name = heading["section"]
            occurrence = _make_occurrence(heading, content_records, order)
            sections[section_name]["occurrences"].append(occurrence)
            section_order.append(
                {
                    "kind": "section",
                    "section": section_name,
                    "heading": heading["heading"],
                    "page_number": heading["page_number"],
                    "line_number": heading["line_number"],
                }
            )
            rank = SECTION_ORDER.index(section_name)
        else:
            combined_id = f"combined-{len(combined_sections) + 1}"
            combined_record = {
                "id": combined_id,
                **_make_occurrence(heading, content_records, order),
                "possible_sections": heading["possible_sections"],
                "uncertainty": True,
                "status": "unresolved_combined",
            }
            combined_sections.append(combined_record)
            for section_name in heading["possible_sections"]:
                sections[section_name]["combined_references"].append(combined_id)
            section_order.append(
                {
                    "kind": "combined",
                    "possible_sections": heading["possible_sections"],
                    "heading": heading["heading"],
                    "page_number": heading["page_number"],
                    "line_number": heading["line_number"],
                }
            )
            rank = min(SECTION_ORDER.index(name) for name in heading["possible_sections"])

        if rank < last_section_rank:
            order_notes.append(
                {
                    "heading": heading["heading"],
                    "page_number": heading["page_number"],
                    "note": "This heading appears outside the usual paper-section order.",
                }
            )
        last_section_rank = max(last_section_rank, rank)

    for section in sections.values():
        has_occurrences = bool(section["occurrences"])
        has_combined_reference = bool(section["combined_references"])
        if has_occurrences and has_combined_reference:
            section["status"] = "partially_detected"
        elif has_occurrences:
            section["status"] = "detected"
        elif has_combined_reference:
            section["status"] = "unresolved_combined"

    first_boundary_index = min(
        (heading["document_index"] for heading in boundaries),
        default=len(records),
    )
    unclassified_segments = _build_unclassified_segments(
        records, first_boundary_index, title_index
    )

    return {
        "page_count": len(pages),
        "title": title,
        "sections": sections,
        "combined_sections": combined_sections,
        "uncertain_candidates": uncertain_candidates,
        "unclassified_segments": unclassified_segments,
        "section_order": section_order,
        "order_notes": order_notes,
        "detected_by": "rules",
    }
