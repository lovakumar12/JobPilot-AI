"""Unit tests for PDF validation, deterministic resume parsing, storage, and LLM mock."""

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from app.services.llm import MockLLMProvider
from app.services.resume import (
    ResumeValidationError,
    parse_resume_deterministic,
    parse_resume_text,
    validate_pdf_upload,
)
from app.services.storage import LocalStorageProvider, S3StorageProvider, StorageError


def test_validate_pdf_upload_accepts_valid_and_rejects_bad_files() -> None:
    assert validate_pdf_upload("My Resume!.pdf", b"%PDF-1.4\nbody") == "My_Resume_.pdf"

    with pytest.raises(ResumeValidationError, match="Only PDF"):
        validate_pdf_upload("resume.docx", b"%PDF-1.4\nbody")

    with pytest.raises(ResumeValidationError, match="not a valid PDF"):
        validate_pdf_upload("fake.pdf", b"not-a-pdf-header")

    with pytest.raises(ResumeValidationError, match="size limit"):
        validate_pdf_upload("big.pdf", b"%PDF-1.4\n" + b"x" * (2 * 1024 * 1024), max_mb=1)


def test_deterministic_parser_extracts_contact_links_experience_and_skills() -> None:
    sample_text = """
    Aarav Sharma
    aarav.sharma@example.com | +91 98765 43210
    https://linkedin.com/in/aarav-sharma
    https://github.com/aaravsharma

    Summary
    AI Engineer with 4.5+ years of experience building LLM and RAG applications.

    Skills
    Python, FastAPI, PyTorch, LangGraph, PostgreSQL, Docker, AWS

    Experience
    Senior AI Engineer at Acme Labs (2022 - Present)

    Education
    B.Tech in Computer Science
    """
    parsed = parse_resume_deterministic(sample_text)
    assert parsed.full_name == "Aarav Sharma"
    assert parsed.email == "aarav.sharma@example.com"
    assert "98765" in parsed.phone
    assert parsed.linkedin_url == "https://linkedin.com/in/aarav-sharma"
    assert parsed.github_url == "https://github.com/aaravsharma"
    assert parsed.years_of_experience == 4.5

    skill_names = {s["skill_name"] for s in parsed.skills}
    assert {"Python", "FastAPI", "PyTorch", "LangGraph", "PostgreSQL", "Docker", "AWS"}.issubset(
        skill_names
    )
    assert len(parsed.experience) == 1
    assert len(parsed.education) == 1


def test_local_storage_save_read_delete_and_signed_url(tmp_path: Path) -> None:
    storage = LocalStorageProvider(
        base_path=str(tmp_path / "vault"),
        signing_secret="super-secret-signing-key-32chars!",
    )
    key = storage.save_bytes("resumes/test.pdf", b"%PDF-1.4 test")
    assert storage.read_bytes(key) == b"%PDF-1.4 test"

    signed_url = storage.create_signed_url(key, expires_in_seconds=120)
    assert "sig=" in signed_url

    with pytest.raises(StorageError):
        storage.save_bytes("../escape.pdf", b"%PDF-1.4")

    storage.delete(key)
    with pytest.raises(StorageError):
        storage.read_bytes(key)


def test_s3_storage_provider_uses_private_aes256_and_presigned_url() -> None:
    mock_client = MagicMock()
    mock_client.generate_presigned_url.return_value = "https://s3.example.com/signed"
    mock_client.get_object.return_value = {"Body": MagicMock(read=lambda: b"%PDF-1.4 s3")}

    s3 = S3StorageProvider(bucket="jobpilot-private", region="ap-south-1", s3_client=mock_client)
    s3.save_bytes("resumes/cv.pdf", b"%PDF-1.4 s3")
    mock_client.put_object.assert_called_once_with(
        Bucket="jobpilot-private",
        Key="resumes/cv.pdf",
        Body=b"%PDF-1.4 s3",
        ContentType="application/pdf",
        ServerSideEncryption="AES256",
    )
    assert s3.read_bytes("resumes/cv.pdf") == b"%PDF-1.4 s3"
    assert s3.create_signed_url("resumes/cv.pdf", 300) == "https://s3.example.com/signed"


def test_parse_resume_text_with_mock_llm_stays_zero_cost() -> None:
    result = parse_resume_text("Jane Doe\njane@example.com\nPython SQL", llm_provider=MockLLMProvider(), use_llm_enrichment=True)
    assert result.email == "jane@example.com"
