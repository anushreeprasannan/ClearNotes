import unittest

from app.research_structure import SECTION_ORDER, detect_research_structure


def make_page(page_number: int, text: str) -> dict:
    return {"page_number": page_number, "text": text}


class ResearchStructureTests(unittest.TestCase):
    def test_all_canonical_sections_are_present_even_when_missing(self):
        result = detect_research_structure([])

        self.assertEqual(result["page_count"], 0)
        self.assertEqual(list(result["sections"]), SECTION_ORDER)
        for section in result["sections"].values():
            self.assertEqual(section["status"], "missing")
            self.assertEqual(section["occurrences"], [])

    def test_recognizes_common_heading_aliases(self):
        cases = [
            ("Abstract", "abstract"),
            ("1. Introduction", "introduction"),
            ("Related Work", "literature_review"),
            ("Materials and Methods", "methodology"),
            ("Findings", "results"),
            ("General Discussion", "discussion"),
            ("Concluding Remarks", "conclusion"),
            ("Study Limitations", "limitations"),
            ("Works Cited", "references"),
        ]

        for heading, section_name in cases:
            with self.subTest(heading=heading):
                result = detect_research_structure(
                    [
                        make_page(
                            1,
                            f"\n{heading}\n\nSection body.\n"
                            if heading.startswith("1.")
                            else f"{heading}\n\nSection body.\n",
                        )
                    ]
                )
                self.assertEqual(
                    result["sections"][section_name]["status"], "detected"
                )
                self.assertEqual(
                    result["sections"][section_name]["occurrences"][0]["heading"],
                    heading,
                )

    def test_subsection_stays_in_parent_section_content(self):
        text = (
            "\n3. Results\n\n"
            "First line.\n"
            "3.1 Experimental Setup\n"
            "Keep this subsection.\n"
            "\n"
            "Still result.\n"
            "\n"
            "4. Discussion\n"
            "\n"
            "Discussion text."
        )
        result = detect_research_structure([make_page(1, text)])
        occurrence = result["sections"]["results"]["occurrences"][0]

        self.assertEqual(
            occurrence["content"],
            "\nFirst line.\n3.1 Experimental Setup\nKeep this subsection.\n\nStill result.\n\n",
        )
        self.assertEqual(occurrence["start_page"], 1)
        self.assertEqual(occurrence["start_line"], 2)
        self.assertEqual(occurrence["end_page"], 1)
        self.assertEqual(occurrence["end_line"], 9)

    def test_words_inside_paragraphs_are_not_headings(self):
        text = (
            "The Introduction describes the context, while Results are discussed later.\n"
            "Nothing in this paragraph is a standalone heading."
        )
        result = detect_research_structure([make_page(1, text)])

        self.assertEqual(result["sections"]["introduction"]["status"], "missing")
        self.assertEqual(result["sections"]["results"]["status"], "missing")
        self.assertEqual(result["unclassified_segments"][0]["content"], text)

    def test_section_content_and_positions_continue_across_pages(self):
        result = detect_research_structure(
            [
                make_page(1, "Introduction\nFirst paragraph.\n"),
                make_page(2, "Second paragraph.\nResults\nFinding text."),
            ]
        )
        occurrence = result["sections"]["introduction"]["occurrences"][0]

        self.assertEqual(
            occurrence["content"],
            "First paragraph.\n\n\n--- Page boundary ---\n\nSecond paragraph.\n",
        )
        self.assertEqual(
            occurrence["content_by_page"],
            [
                {"page_number": 1, "start_line": 2, "end_line": 2, "text": "First paragraph.\n"},
                {"page_number": 2, "start_line": 1, "end_line": 1, "text": "Second paragraph.\n"},
            ],
        )
        self.assertEqual(
            (occurrence["start_page"], occurrence["start_line"]), (1, 1)
        )
        self.assertEqual((occurrence["end_page"], occurrence["end_line"]), (2, 1))

    def test_content_string_marks_page_boundary_without_newline(self):
        result = detect_research_structure(
            [
                make_page(1, "Introduction\nFirst fragment without newline"),
                make_page(2, "Second fragment\nResults\nFinding."),
            ]
        )
        occurrence = result["sections"]["introduction"]["occurrences"][0]

        self.assertEqual(
            occurrence["content_by_page"],
            [
                {"page_number": 1, "start_line": 2, "end_line": 2, "text": "First fragment without newline"},
                {"page_number": 2, "start_line": 1, "end_line": 1, "text": "Second fragment\n"},
            ],
        )
        self.assertIn("--- Page boundary ---", occurrence["content"])

    def test_genuine_numbered_main_heading_uses_blank_line_isolation(self):
        result = detect_research_structure(
            [make_page(1, "Earlier text.\n\n3. Results\n\nFinding text.")]
        )

        occurrence = result["sections"]["results"]["occurrences"][0]
        self.assertEqual(occurrence["heading"], "3. Results")
        self.assertEqual(occurrence["start_line"], 3)

    def test_numbered_heading_with_blank_line_before_only_is_uncertain(self):
        result = detect_research_structure(
            [make_page(1, "Introduction\nIntro text.\n\n3. Results\nFinding text.")]
        )

        self.assertEqual(result["sections"]["results"]["status"], "missing")
        intro = result["sections"]["introduction"]["occurrences"][0]
        self.assertIn("\n\n3. Results\nFinding text.", intro["content"])
        self.assertEqual(result["uncertain_candidates"][0]["heading"], "3. Results")

    def test_numbered_heading_with_blank_line_after_only_is_uncertain(self):
        result = detect_research_structure(
            [make_page(1, "Introduction\nIntro text.\n3. Results\n\nFinding text.")]
        )

        self.assertEqual(result["sections"]["results"]["status"], "missing")
        intro = result["sections"]["introduction"]["occurrences"][0]
        self.assertIn("3. Results\n\nFinding text.", intro["content"])
        self.assertEqual(result["uncertain_candidates"][0]["heading"], "3. Results")

    def test_numbered_heading_at_page_start_is_uncertain(self):
        result = detect_research_structure(
            [make_page(1, "Introduction\nIntro text."), make_page(2, "3. Results\n\nFinding text.")]
        )

        self.assertEqual(result["sections"]["results"]["status"], "missing")
        intro = result["sections"]["introduction"]["occurrences"][0]
        self.assertIn("3. Results\n\nFinding text.", intro["content"])
        self.assertEqual(result["uncertain_candidates"][0]["page_number"], 2)
        self.assertEqual(result["uncertain_candidates"][0]["line_number"], 1)

    def test_numbered_list_item_isolated_on_both_sides_is_indistinguishable(self):
        result = detect_research_structure(
            [make_page(1, "Instructions:\n\n3. Results\n\nContinue with step four.")]
        )

        # With only text and spacing available, an isolated list item can still
        # satisfy the numbered-heading rule.
        occurrence = result["sections"]["results"]["occurrences"][0]
        self.assertEqual(occurrence["heading"], "3. Results")
        self.assertEqual(occurrence["content"], "\nContinue with step four.")

    def test_numbered_alias_without_isolation_is_uncertain_and_not_a_boundary(self):
        result = detect_research_structure(
            [make_page(1, "Introduction\nIntro text.\n3. Results\nA numbered list entry.")]
        )

        self.assertEqual(result["sections"]["results"]["status"], "missing")
        intro = result["sections"]["introduction"]["occurrences"][0]
        self.assertIn("3. Results\nA numbered list entry.", intro["content"])
        self.assertEqual(result["uncertain_candidates"][0]["heading"], "3. Results")

    def test_unnumbered_standalone_heading_needs_no_blank_line(self):
        result = detect_research_structure([make_page(1, "Results\nFinding text.")])

        self.assertEqual(result["sections"]["results"]["status"], "detected")

    def test_unnumbered_heading_is_detected_without_blank_lines(self):
        result = detect_research_structure(
            [make_page(1, "Introduction\nIntro text.\nResults\nFinding text.")]
        )

        self.assertEqual(result["sections"]["results"]["status"], "detected")
        self.assertEqual(
            result["sections"]["results"]["occurrences"][0]["heading"], "Results"
        )

    def test_abstract_requires_an_explicit_abstract_heading(self):
        result = detect_research_structure(
            [make_page(1, "Summary\nThis paper presents a study.\nIntroduction\nContext.")]
        )

        self.assertEqual(result["sections"]["abstract"]["status"], "missing")
        self.assertEqual(result["sections"]["abstract"]["occurrences"], [])

    def test_combined_heading_content_is_stored_once(self):
        result = detect_research_structure(
            [make_page(1, "Results and Discussion\nShared content.\nConclusion\nClosing content.")]
        )

        self.assertEqual(len(result["combined_sections"]), 1)
        combined = result["combined_sections"][0]
        self.assertEqual(combined["content"], "Shared content.\n")
        self.assertEqual(combined["possible_sections"], ["results", "discussion"])
        self.assertTrue(combined["uncertainty"])
        self.assertEqual(result["sections"]["results"]["status"], "unresolved_combined")
        self.assertEqual(result["sections"]["discussion"]["status"], "unresolved_combined")
        self.assertEqual(result["sections"]["results"]["occurrences"], [])
        self.assertEqual(result["sections"]["discussion"]["occurrences"], [])

    def test_numbered_combined_heading_with_blank_lines_on_both_sides_is_boundary(self):
        result = detect_research_structure(
            [make_page(1, "Earlier text.\n\n3. Results and Discussion\n\nShared content.")]
        )

        self.assertEqual(len(result["combined_sections"]), 1)
        combined = result["combined_sections"][0]
        self.assertEqual(combined["heading"], "3. Results and Discussion")
        self.assertEqual(combined["content"], "\nShared content.")
        self.assertEqual(combined["possible_sections"], ["results", "discussion"])
        self.assertEqual(result["sections"]["results"]["occurrences"], [])
        self.assertEqual(result["sections"]["discussion"]["occurrences"], [])

    def test_numbered_combined_heading_with_one_blank_neighbor_is_uncertain(self):
        result = detect_research_structure(
            [
                make_page(
                    1,
                    "Introduction\nIntro text.\n\n3. Results and Discussion\nShared content.",
                )
            ]
        )

        self.assertEqual(result["combined_sections"], [])
        self.assertEqual(result["sections"]["results"]["status"], "missing")
        self.assertEqual(result["sections"]["discussion"]["status"], "missing")
        self.assertEqual(result["sections"]["results"]["occurrences"], [])
        self.assertEqual(result["sections"]["discussion"]["occurrences"], [])
        intro = result["sections"]["introduction"]["occurrences"][0]
        self.assertIn("\n\n3. Results and Discussion\nShared content.", intro["content"])
        self.assertEqual(
            result["uncertain_candidates"],
            [
                {
                    "heading": "3. Results and Discussion",
                    "page_number": 1,
                    "line_number": 4,
                    "possible_sections": ["results", "discussion"],
                    "confidence": "low",
                    "reason": "numbered heading lacks blank lines on both sides",
                }
            ],
        )

    def test_numbered_combined_heading_with_no_blank_neighbors_is_uncertain(self):
        result = detect_research_structure(
            [
                make_page(
                    1,
                    "Introduction\nIntro text.\n3. Results and Discussion\nShared content.",
                )
            ]
        )

        self.assertEqual(result["combined_sections"], [])
        self.assertEqual(result["sections"]["results"]["status"], "missing")
        self.assertEqual(result["sections"]["discussion"]["status"], "missing")
        self.assertEqual(result["sections"]["results"]["occurrences"], [])
        self.assertEqual(result["sections"]["discussion"]["occurrences"], [])
        intro = result["sections"]["introduction"]["occurrences"][0]
        self.assertIn("3. Results and Discussion\nShared content.", intro["content"])
        self.assertEqual(len(result["uncertain_candidates"]), 1)
        self.assertEqual(
            result["uncertain_candidates"][0]["possible_sections"],
            ["results", "discussion"],
        )

    def test_numbered_combined_heading_with_both_sides_blank_is_conserved_once(self):
        pages = [
            make_page(
                1,
                "A Study of Research Systems\n\n"
                "Introduction\nIntro text.\n\n"
                "3. Results and Discussion\n\nShared content.",
            )
        ]
        result = detect_research_structure(pages)
        represented = {}

        def add_line(page_number, line_number, source_line):
            key = (page_number, line_number)
            self.assertNotIn(key, represented, f"Source line represented twice: {key}")
            represented[key] = source_line

        def add_content_pages(content_pages):
            for fragment in content_pages:
                for offset, source_line in enumerate(fragment["text"].splitlines(keepends=True)):
                    add_line(fragment["page_number"], fragment["start_line"] + offset, source_line)

        if result["title"]["source_text"] is not None:
            add_line(
                result["title"]["start_page"],
                result["title"]["start_line"],
                result["title"]["source_text"],
            )
        for section in result["sections"].values():
            for occurrence in section["occurrences"]:
                add_line(occurrence["start_page"], occurrence["start_line"], occurrence["heading_source_text"])
                add_content_pages(occurrence["content_by_page"])
        for combined in result["combined_sections"]:
            add_line(combined["start_page"], combined["start_line"], combined["heading_source_text"])
            add_content_pages(combined["content_by_page"])
        for segment in result["unclassified_segments"]:
            add_content_pages(segment["content_by_page"])

        expected = {
            (page["page_number"], line_number): source_line
            for page in pages
            for line_number, source_line in enumerate(
                page["text"].splitlines(keepends=True), start=1
            )
        }
        self.assertEqual(represented, expected)

    def test_combined_heading_spanning_pages_keeps_positions_and_content_once(self):
        result = detect_research_structure(
            [
                make_page(1, "Results and Discussion\nFirst page fragment"),
                make_page(2, "Second page fragment\nConclusion\nClosing."),
            ]
        )

        combined = result["combined_sections"][0]
        self.assertEqual((combined["start_page"], combined["start_line"]), (1, 1))
        self.assertEqual((combined["end_page"], combined["end_line"]), (2, 1))
        self.assertEqual(
            combined["content_by_page"],
            [
                {"page_number": 1, "start_line": 2, "end_line": 2, "text": "First page fragment"},
                {"page_number": 2, "start_line": 1, "end_line": 1, "text": "Second page fragment\n"},
            ],
        )
        self.assertIn("--- Page boundary ---", combined["content"])
        self.assertEqual(result["sections"]["results"]["occurrences"], [])
        self.assertEqual(result["sections"]["discussion"]["occurrences"], [])

    def test_individual_and_combined_occurrences_are_partially_detected(self):
        result = detect_research_structure(
            [make_page(1, "Results\nSeparate result.\nResults and Discussion\nShared result.")]
        )

        self.assertEqual(result["sections"]["results"]["status"], "partially_detected")
        self.assertEqual(len(result["sections"]["results"]["occurrences"]), 1)
        self.assertEqual(result["sections"]["discussion"]["status"], "unresolved_combined")

    def test_repeated_sections_remain_separate_occurrences(self):
        result = detect_research_structure(
            [make_page(1, "Results\nFirst result.\nResults\nSecond result.")]
        )
        occurrences = result["sections"]["results"]["occurrences"]

        self.assertEqual(len(occurrences), 2)
        self.assertEqual([item["content"] for item in occurrences], ["First result.\n", "Second result."])
        self.assertLess(occurrences[0]["order"], occurrences[1]["order"])

    def test_unconventional_order_is_reported_without_reordering_sections(self):
        result = detect_research_structure(
            [make_page(1, "References\nRef text.\nIntroduction\nIntro text.")]
        )

        self.assertEqual(
            [entry["section"] for entry in result["section_order"]],
            ["references", "introduction"],
        )
        self.assertEqual(len(result["order_notes"]), 1)
        self.assertEqual(result["order_notes"][0]["heading"], "Introduction")

    def test_uncertain_heading_stays_in_content_and_is_flagged(self):
        text = "Introduction\nContext.\n3. Novel Framework\nFramework details."
        result = detect_research_structure([make_page(1, text)])
        introduction = result["sections"]["introduction"]["occurrences"][0]

        self.assertEqual(
            introduction["content"], "Context.\n3. Novel Framework\nFramework details."
        )
        self.assertEqual(
            result["uncertain_candidates"],
            [{
                "heading": "3. Novel Framework",
                "page_number": 1,
                "line_number": 3,
                "possible_sections": [],
                "confidence": "low",
                "reason": "unrecognized numbered main-heading candidate",
            }],
        )

    def test_title_candidate_is_uncertain_and_preamble_is_preserved(self):
        text = (
            "A Study of Research Methods\n"
            "Alice Smith\n"
            "\n"
            "Abstract\n"
            "Abstract content."
        )
        result = detect_research_structure([make_page(1, text)])

        self.assertEqual(result["title"]["text"], "A Study of Research Methods")
        self.assertEqual(result["title"]["status"], "uncertain")
        self.assertEqual(
            result["unclassified_segments"][0]["content"], "Alice Smith\n\n"
        )

    def test_title_filter_skips_common_author_and_publication_metadata(self):
        metadata_lines = [
            "University of Example",
            "Alice Smith, Bob Jones",
            "Department of Computer Science",
            "Proceedings of the Annual Research Conference",
        ]

        for metadata in metadata_lines:
            with self.subTest(metadata=metadata):
                result = detect_research_structure(
                    [make_page(1, f"{metadata}\nA Study of Research Systems\nAbstract\nText.")]
                )
                self.assertEqual(result["title"]["text"], "A Study of Research Systems")
                self.assertEqual(result["title"]["status"], "uncertain")

    def test_multiple_plausible_title_lines_remain_uncertain(self):
        result = detect_research_structure(
            [make_page(1, "A Study of Research Systems\nA Framework for Language Models\nAbstract\nText.")]
        )

        self.assertEqual(result["title"]["status"], "uncertain")
        self.assertIsNone(result["title"]["text"])
        self.assertEqual(len(result["title"]["candidates"]), 2)
        self.assertEqual(
            result["unclassified_segments"][0]["content"],
            "A Study of Research Systems\nA Framework for Language Models\n",
        )

    def test_unclassified_text_is_preserved_when_no_sections_are_found(self):
        text = "A short unstructured document.\nSecond line."
        result = detect_research_structure([make_page(1, text)])

        self.assertEqual(result["unclassified_segments"][0]["content"], text)
        self.assertEqual(result["title"]["status"], "missing")

    def test_all_output_records_are_json_serializable(self):
        import json

        result = detect_research_structure(
            [make_page(1, "Title Candidate for Research\nAbstract\nText.")]
        )

        self.assertIsInstance(json.dumps(result), str)

    def test_page_inputs_are_validated(self):
        invalid_inputs = [
            (None, "pages must be a list"),
            (["not a page"], "must be a dictionary"),
            ([{"text": "Missing page number"}], "positive integer page_number"),
            ([make_page(0, "Text")], "positive integer page_number"),
            ([make_page(True, "Text")], "positive integer page_number"),
            ([{"page_number": 1, "text": None}], "text as a string"),
            ([make_page(1, "One"), make_page(1, "Duplicate")], "Duplicate page_number"),
        ]

        for pages, message in invalid_inputs:
            with self.subTest(pages=pages):
                with self.assertRaisesRegex(ValueError, message):
                    detect_research_structure(pages)

    def test_all_sections_have_consistent_fields_for_each_status(self):
        results = [
            detect_research_structure([make_page(1, "Results\nText.")]),
            detect_research_structure([make_page(1, "No section headings here.")]),
            detect_research_structure(
                [make_page(1, "Results\nText.\nResults and Discussion\nShared.")]
            ),
            detect_research_structure([make_page(1, "Results and Discussion\nShared.")]),
        ]
        expected_fields = {"status", "occurrences", "combined_references"}

        for result in results:
            self.assertEqual(set(result["sections"]), set(SECTION_ORDER))
            for section in result["sections"].values():
                self.assertEqual(set(section), expected_fields)
                self.assertIn(
                    section["status"],
                    {"detected", "missing", "partially_detected", "unresolved_combined"},
                )

    def test_source_lines_are_represented_exactly_once(self):
        pages = [
            make_page(
                1,
                "A Study of Research Systems\nAuthor, Example\n\n"
                "Introduction\nIntro text.\n\n"
                "Results and Discussion\nCombined first fragment",
            ),
            make_page(2, "Combined second fragment\nConclusion\nClosing text."),
        ]
        result = detect_research_structure(pages)
        represented = {}

        def add_line(page_number, line_number, source_line):
            key = (page_number, line_number)
            self.assertNotIn(key, represented, f"Source line represented twice: {key}")
            represented[key] = source_line

        def add_content_pages(content_pages):
            for fragment in content_pages:
                lines = fragment["text"].splitlines(keepends=True)
                for offset, source_line in enumerate(lines):
                    add_line(
                        fragment["page_number"],
                        fragment["start_line"] + offset,
                        source_line,
                    )

        if result["title"]["source_text"] is not None:
            add_line(
                result["title"]["start_page"],
                result["title"]["start_line"],
                result["title"]["source_text"],
            )

        for section in result["sections"].values():
            for occurrence in section["occurrences"]:
                add_line(
                    occurrence["start_page"],
                    occurrence["start_line"],
                    occurrence["heading_source_text"],
                )
                add_content_pages(occurrence["content_by_page"])

        for combined in result["combined_sections"]:
            add_line(
                combined["start_page"],
                combined["start_line"],
                combined["heading_source_text"],
            )
            add_content_pages(combined["content_by_page"])

        for segment in result["unclassified_segments"]:
            add_content_pages(segment["content_by_page"])

        expected = {}
        for page in pages:
            for line_number, source_line in enumerate(
                page["text"].splitlines(keepends=True), start=1
            ):
                expected[(page["page_number"], line_number)] = source_line

        self.assertEqual(represented, expected)


if __name__ == "__main__":
    unittest.main()
