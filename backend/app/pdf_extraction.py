import pymupdf


def extract_pdf_text(pdf_bytes: bytes) -> dict:
    """Extract text from each page of a PDF held in memory."""
    try:
        with pymupdf.open(stream=pdf_bytes, filetype="pdf") as document:
            if document.is_encrypted:
                raise ValueError("Password-protected PDFs are not supported.")

            pages = []
            for page_number, page in enumerate(document, start=1):
                pages.append(
                    {
                        "page_number": page_number,
                        "text": page.get_text("text"),
                    }
                )

            combined_text = "\n".join(page["text"] for page in pages)
            return {
                "page_count": document.page_count,
                "pages": pages,
                "text": combined_text,
            }
    except ValueError:
        raise
    except (pymupdf.FileDataError, RuntimeError) as error:
        raise ValueError("The uploaded file is not a valid or readable PDF.") from error
