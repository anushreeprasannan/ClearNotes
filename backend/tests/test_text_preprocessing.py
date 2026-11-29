import unittest
from unittest.mock import patch

from app.text_preprocessing import preprocess_extracted_pages


class PreprocessExtractedPagesTests(unittest.TestCase):
    def test_joins_confidently_spaced_uppercase_words(self):
        result = preprocess_extracted_pages(
            [{
                "page_number": 1,
                "text": "T H E O R Y O F C O M P U T A T I O N",
            }]
        )

        self.assertEqual(result["pages"][0]["text"], "THEORY OF COMPUTATION")
        self.assertEqual(result["pages"][0]["lines_for_review"], [])

    def test_joins_heading_sequence_before_number(self):
        result = preprocess_extracted_pages(
            [{
                "page_number": 1,
                "text": "T H E O R Y O F C O M P U T A T I O N P R O J E C T G R O U P 8",
            }]
        )

        self.assertEqual(
            result["pages"][0]["text"],
            "THEORY OF COMPUTATION PROJECT GROUP 8",
        )
        self.assertEqual(result["pages"][0]["lines_for_review"], [])

    def test_reconstructs_candidate_surrounded_by_ordinary_words(self):
        result = preprocess_extracted_pages(
            [{
                "page_number": 1,
                "text": "Heading: T H E O R Y O F C O M P U T A T I O N 8 credits",
            }]
        )

        self.assertEqual(
            result["pages"][0]["text"],
            "Heading: THEORY OF COMPUTATION 8 credits",
        )

    def test_unfamiliar_spaced_term_is_preserved_and_flagged(self):
        original = "A Q Z X J V B N M 8"
        result = preprocess_extracted_pages(
            [{"page_number": 3, "text": original}]
        )

        self.assertEqual(result["pages"][0]["text"], original)
        self.assertEqual(
            result["pages"][0]["lines_for_review"],
            [{"line_number": 1, "text": original}],
        )

    def test_normal_text_spacing_is_unchanged(self):
        original = "THE METHOD USES A MODEL."
        result = preprocess_extracted_pages(
            [{"page_number": 4, "text": original}]
        )

        self.assertEqual(result["pages"][0]["text"], original)

    def test_unsegmentable_spaced_letters_are_preserved_and_flagged(self):
        original = "Q Z X J V B N M"
        result = preprocess_extracted_pages(
            [{"page_number": 2, "text": original}]
        )

        self.assertEqual(result["pages"][0]["text"], original)
        self.assertEqual(
            result["pages"][0]["lines_for_review"],
            [{"line_number": 1, "text": original}],
        )

    def test_ambiguous_spaced_letters_are_preserved_and_flagged(self):
        original = "A B C D E F G H"
        two_valid_segmentations = {"ab", "cdefgh", "abcd", "efgh"}
        with patch(
            "app.text_preprocessing.SPACING_WORDS",
            two_valid_segmentations,
        ):
            result = preprocess_extracted_pages(
                [{"page_number": 5, "text": original}]
            )

        self.assertEqual(result["pages"][0]["text"], original)
        self.assertEqual(
            result["pages"][0]["lines_for_review"],
            [{"line_number": 1, "text": original}],
        )

    def test_cleanup_keeps_paragraphs_and_page_information(self):
        result = preprocess_extracted_pages(
            [{
                "page_number": 7,
                "text": "First   paragraph.\r\n\r\nSecond\x00 paragraph.\x0b",
            }]
        )
        page = result["pages"][0]

        self.assertEqual(page["page_number"], 7)
        self.assertEqual(page["raw_text"], "First   paragraph.\r\n\r\nSecond\x00 paragraph.\x0b")
        self.assertEqual(page["text"], "First paragraph.\n\nSecond paragraph.")
        self.assertEqual(page["character_count"], len("Firstparagraph.Secondparagraph."))

    def test_sparse_pages_are_flagged_and_remain_in_combined_text(self):
        result = preprocess_extracted_pages(
            [{"page_number": 1, "text": "Text"}, {"page_number": 2, "text": "x"}]
        )

        self.assertTrue(result["pages"][0]["is_low_content"])
        self.assertIn("--- Page 2 ---", result["text"])
        self.assertEqual(result["page_count"], 2)


if __name__ == "__main__":
    unittest.main()
