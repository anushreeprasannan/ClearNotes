from fastapi import (
    Cookie,
    Depends,
    FastAPI,
    File,
    HTTPException,
    Response,
    UploadFile,
    status,
)
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import GUEST_SESSION_COOKIE_NAME, settings
from app.db.session import get_db
from app.guest_sessions import create_guest_session, get_valid_guest_session
from app.models import GuestSession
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
    allow_credentials=True,
)


@app.get("/api/health")
def health_check():
    """Return a simple status message to confirm that the API is running."""
    return {
        "status": "success",
        "message": "ClearNotes backend is running.",
    }


@app.post("/api/guest-session")
async def bootstrap_guest_session(
    response: Response,
    guest_token: str | None = Cookie(
        default=None,
        alias=GUEST_SESSION_COOKIE_NAME,
    ),
    db: AsyncSession = Depends(get_db),
):
    """Reuse a valid guest session or create one and set its secure cookie."""
    guest_session: GuestSession | None = None
    if guest_token is not None:
        try:
            guest_session = await get_valid_guest_session(db, guest_token)
        except ValueError:
            # Malformed cookies are treated like missing sessions.
            guest_session = None

    if guest_session is None:
        guest_session, raw_token = await create_guest_session(db)
        try:
            await db.commit()
        except Exception as error:
            try:
                await db.rollback()
            except Exception:
                # Keep the response generic; never expose database internals.
                pass
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Could not create a guest session.",
            ) from error

        response.set_cookie(
            key=GUEST_SESSION_COOKIE_NAME,
            value=raw_token,
            expires=guest_session.expires_at,
            httponly=True,
            secure=settings.guest_cookie_secure,
            samesite="lax",
            path="/",
        )

    return {
        "status": "active",
        "expires_at": guest_session.expires_at.isoformat(),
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
