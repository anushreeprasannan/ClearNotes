import re
import unicodedata


LOW_CONTENT_THRESHOLD = 50

# A deliberately small vocabulary makes character-spacing repair conservative.
# Add words only when they can be segmented unambiguously in likely PDF lines.
SPACING_WORDS = {
    "abstract", "analysis", "and", "applications", "approach", "are",
    "artificial", "based", "by", "computation", "computer", "data",
    "deep", "design", "development", "for", "from", "in", "intelligence",
    "is", "learning", "machine", "method", "methods", "model", "models",
    "network", "networks", "of", "on", "paper", "research", "results",
    "science", "study", "the", "theory", "to", "with", "project", "group",
}

SINGLE_UPPERCASE_TOKEN = re.compile(r"^[A-Z]$")
NON_WHITESPACE_TOKEN = re.compile(r"\S+")
SPACES_AND_TABS = re.compile(r"[ \t]+")
REPEATED_LINE_BREAKS = re.compile(r"\n{3,}")


def _segment_spaced_capital_letters(line: str) -> list[str] | None:
    """Return one confident word segmentation, or None when it is ambiguous."""
    letters = line.replace(" ", "").lower()
    possible: list[list[str]] = [[] for _ in range(len(letters) + 1)]
    possible[0] = [[]]

    for start in range(len(letters)):
        if not possible[start]:
            continue
        for end in range(start + 2, len(letters) + 1):
            word = letters[start:end]
            if word in SPACING_WORDS:
                for previous in possible[start]:
                    candidate = previous + [word]
                    if candidate not in possible[end]:
                        possible[end].append(candidate)
                    # Two alternatives are enough to know the result is ambiguous.
                    if len(possible[end]) > 1:
                        possible[end] = possible[end][:2]

    if len(possible[-1]) == 1:
        return [word.upper() for word in possible[-1][0]]
    return None


def _clean_page_text(raw_text: str) -> tuple[str, list[dict]]:
    """Normalize whitespace without joining lines or paragraph boundaries."""
    normalized = raw_text.replace("\r\n", "\n").replace("\r", "\n")

    # Drop control characters such as NUL and vertical tab, but retain line breaks
    # and tabs because they are handled as whitespace below.
    normalized = "".join(
        character
        for character in normalized
        if character in "\n\t" or unicodedata.category(character) != "Cc"
    )

    cleaned_lines = []
    lines_for_review = []
    for line_number, line in enumerate(normalized.split("\n"), start=1):
        line = SPACES_AND_TABS.sub(" ", line).strip()

        original_line = line
        tokens = list(NON_WHITESPACE_TOKEN.finditer(line))
        replacements = []
        has_uncertain_candidate = False
        token_index = 0

        while token_index < len(tokens):
            if not SINGLE_UPPERCASE_TOKEN.fullmatch(tokens[token_index].group()):
                token_index += 1
                continue

            run_start = token_index
            while (
                token_index < len(tokens)
                and SINGLE_UPPERCASE_TOKEN.fullmatch(tokens[token_index].group())
            ):
                token_index += 1
            run_end = token_index
            run_length = run_end - run_start

            # Short initialisms and abbreviations are left alone.
            if run_length < 8:
                continue

            first_token = tokens[run_start]
            last_token = tokens[run_end - 1]
            candidate = line[first_token.start():last_token.end()]
            words = _segment_spaced_capital_letters(candidate)
            if words:
                replacements.append(
                    (first_token.start(), last_token.end(), " ".join(words))
                )
            else:
                has_uncertain_candidate = True

        # Apply edits from right to left so earlier character offsets stay valid.
        for start, end, replacement in reversed(replacements):
            line = line[:start] + replacement + line[end:]

        if has_uncertain_candidate:
            lines_for_review.append(
                {"line_number": line_number, "text": original_line}
            )

        cleaned_lines.append(line)

    cleaned_text = "\n".join(cleaned_lines).strip()
    # Keep paragraph breaks, while avoiding runs of three or more blank lines.
    cleaned_text = REPEATED_LINE_BREAKS.sub("\n\n", cleaned_text)
    return cleaned_text, lines_for_review


def preprocess_extracted_pages(
    pages: list[dict], low_content_threshold: int = LOW_CONTENT_THRESHOLD
) -> dict:
    """Clean extracted page text while retaining its source page information."""
    processed_pages = []

    for page in pages:
        raw_text = page.get("text", "")
        cleaned_text, lines_for_review = _clean_page_text(raw_text)
        character_count = sum(not character.isspace() for character in cleaned_text)

        processed_pages.append(
            {
                "page_number": page["page_number"],
                "raw_text": raw_text,
                "text": cleaned_text,
                "character_count": character_count,
                "is_low_content": character_count < low_content_threshold,
                "lines_for_review": lines_for_review,
            }
        )

    combined_text = "\n\n".join(
        f"--- Page {page['page_number']} ---\n{page['text']}"
        for page in processed_pages
    )

    return {
        "page_count": len(processed_pages),
        "pages": processed_pages,
        "text": combined_text,
    }
