from fastapi import FastAPI, File, HTTPException, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware

from app.pdf_extraction import extract_pdf_text
from app.research_structure import detect_research_structure
from app.text_preprocessing import preprocess_extracted_pages

MAX_UPLOAD_SIZE = 20 * 1024 * 1024  # 20 MB

# Create the FastAPI application and set the name shown in its API documentation.
app = FastAPI(title="ClearNotes API")

# Allow the local Vite frontend to make requests to this backend during development.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health_check():
    """Return a simple status message to confirm that the API is running."""
    return {
        "status": "success",
        "message": "ClearNotes backend is running.",
    }


@app.post("/api/papers/extract")
async def extract_uploaded_pdf(file: UploadFile = File(...)):
    """Receive a PDF upload and return its extracted text."""
    filename = file.filename or ""
    if not filename.lower().endswith(".pdf"):
        await file.close()
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Please upload a PDF file.",
        )

    try:
        # Read at most one byte beyond the limit so oversized files can be detected.
        pdf_bytes = await file.read(MAX_UPLOAD_SIZE + 1)
    finally:
        await file.close()

    if len(pdf_bytes) > MAX_UPLOAD_SIZE:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="The PDF exceeds the 20 MB upload limit.",
        )

    # A PDF normally starts with this marker near the beginning of the file.
    if b"%PDF-" not in pdf_bytes[:1024]:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="The uploaded file does not appear to be a PDF.",
        )

    try:
        extraction = extract_pdf_text(pdf_bytes)
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(error),
        ) from error

    processed_extraction = preprocess_extracted_pages(extraction["pages"])

    if not any(page["text"].strip() for page in processed_extraction["pages"]):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="No extractable text was found in the PDF.",
        )

    research_structure = detect_research_structure(processed_extraction["pages"])

    return {
        "filename": filename,
        **processed_extraction,
        "research_structure": research_structure,
    }
