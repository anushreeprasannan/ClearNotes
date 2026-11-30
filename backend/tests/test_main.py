import asyncio
import io
import unittest
from unittest.mock import patch

from fastapi import HTTPException
from starlette.datastructures import UploadFile

from app.main import extract_uploaded_pdf
from app.research_structure import detect_research_structure


def make_upload(filename: str = "paper.pdf") -> UploadFile:
    return UploadFile(file=io.BytesIO(b"%PDF-1.7 test payload"), filename=filename)


class ExtractUploadedPdfIntegrationTests(unittest.TestCase):
    def test_success_returns_structure_and_preserves_existing_response_fields(self):
        raw_pages = [
            {
                "page_number": 1,
                "text": "  A Study of Research Systems  \n\nIntroduction\nContext.\n\nResults\nFindings.\n",
            }
        ]

        with (
            patch("app.main.extract_pdf_text", return_value={"pages": raw_pages}),
            patch(
                "app.main.detect_research_structure",
                wraps=detect_research_structure,
            ) as detector,
        ):
            response = asyncio.run(extract_uploaded_pdf(make_upload()))

        detector_pages = detector.call_args.args[0]
        self.assertEqual(detector_pages, response["pages"])
        self.assertIsNot(detector_pages, raw_pages)
        self.assertEqual(detector_pages[0]["raw_text"], raw_pages[0]["text"])
        self.assertEqual(
            detector_pages[0]["text"],
            "A Study of Research Systems\n\nIntroduction\nContext.\n\nResults\nFindings.",
        )

        self.assertEqual(response["filename"], "paper.pdf")
        self.assertEqual(response["page_count"], 1)
        self.assertEqual(
            set(response),
            {"filename", "page_count", "pages", "text", "research_structure"},
        )
        self.assertEqual(
            set(response["pages"][0]),
            {
                "page_number",
                "raw_text",
                "text",
                "character_count",
                "is_low_content",
                "lines_for_review",
            },
        )
        self.assertEqual(
            response["text"],
            "--- Page 1 ---\nA Study of Research Systems\n\nIntroduction\nContext.\n\nResults\nFindings.",
        )
        self.assertEqual(
            response["research_structure"]["sections"]["introduction"]["status"],
            "detected",
        )
        self.assertEqual(
            response["research_structure"]["sections"]["results"]["status"],
            "detected",
        )

    def test_empty_extracted_text_returns_422_without_calling_detector(self):
        with (
            patch(
                "app.main.extract_pdf_text",
                return_value={"pages": [{"page_number": 1, "text": "  \n\n"}]},
            ),
            patch("app.main.detect_research_structure") as detector,
        ):
            with self.assertRaises(HTTPException) as raised:
                asyncio.run(extract_uploaded_pdf(make_upload()))

        self.assertEqual(raised.exception.status_code, 422)
        detector.assert_not_called()

    def test_pdf_extraction_value_error_still_returns_400(self):
        with patch(
            "app.main.extract_pdf_text",
            side_effect=ValueError("The uploaded file is not a valid or readable PDF."),
        ):
            with self.assertRaises(HTTPException) as raised:
                asyncio.run(extract_uploaded_pdf(make_upload()))

        self.assertEqual(raised.exception.status_code, 400)
        self.assertEqual(
            raised.exception.detail,
            "The uploaded file is not a valid or readable PDF.",
        )


if __name__ == "__main__":
    unittest.main()
