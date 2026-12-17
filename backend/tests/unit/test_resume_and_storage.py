"""Unit tests for PDF validation, deterministic resume parsing, storage, and LLM mock."""

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from app.core.config import Settings
from app.models.candidate import CandidateProfile, CandidateSkill, Resume
from app.services.llm import MockLLMProvider
from app.services.resume import (
    ResumeValidationError,
    parse_resume_deterministic,
    parse_resume_text,
    validate_pdf_upload,
)
from app.services.storage import (
    LocalStorageProvider,
    S3StorageProvider,
    StorageError,
    restore_snapshot_from_mongo,
    sync_snapshot_to_mongo,
)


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


def test_mongo_backup_and_restore_roundtrip_and_pg_url_normalization(
    db_session_factory, tmp_path: Path, monkeypatch
) -> None:
    # Verify Render/Supabase postgres:// scheme normalization
    s_norm = Settings(
        app_secret_key="x" * 32,
        database_url="postgres://user:pass@host:5432/db",
    )
    assert s_norm.database_url == "postgresql+psycopg://user:pass@host:5432/db"

    # Verify Render fallback when DATABASE_URL is absent
    monkeypatch.setenv("RENDER", "true")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    s_render = Settings(app_secret_key="x" * 32)
    assert s_render.database_url == "sqlite:////tmp/jobpilot.db"
    monkeypatch.delenv("RENDER", raising=False)

    stored_docs: dict[str, dict] = {}

    class FakeCollection:
        def replace_one(self, flt, doc, upsert=False):
            stored_docs[doc["_id"]] = doc

        def find_one(self, flt):
            return stored_docs.get(flt.get("_id"))

    class FakeDB:
        def __getitem__(self, name: str):
            return FakeCollection()

    class FakeMongoClient:
        def __getitem__(self, name: str):
            return FakeDB()

        def close(self) -> None:
            pass

    storage_src = LocalStorageProvider(str(tmp_path / "src"), signing_secret="x" * 32)
    storage_src.save_bytes("resumes/v1.pdf", b"%PDF-1.4 resume-content")

    with db_session_factory() as db:
        prof = CandidateProfile(full_name="Lova Kumar", email="kumarlovap@gmail.com", is_verified=True)
        prof.skills.append(CandidateSkill(skill_name="Python", normalized_name="python", category="technical"))
        prof.resumes.append(
            Resume(
                version_label="v1",
                original_filename="resume.pdf",
                storage_backend="local",
                storage_key="resumes/v1.pdf",
                file_size_bytes=23,
                sha256_checksum="abc123",
                extracted_text="Python AI Engineer",
                is_active=True,
                is_verified=True,
            )
        )
        db.add(prof)
        db.commit()

        sync_res = sync_snapshot_to_mongo(
            db,
            Settings(app_secret_key="x" * 32, mongodb_uri="mongodb+srv://fake", mongodb_db_name="jobpilot_ai"),
            storage=storage_src,
            mongo_client=FakeMongoClient(),
        )
        assert sync_res["has_candidate_vault"] is True
        assert sync_res["resumes_count"] == 1

    # Fresh empty database + storage recovers cleanly from MongoDB snapshot
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool
    from app.models import Base

    engine2 = create_engine("sqlite+pysqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine2)
    sf2 = sessionmaker(autocommit=False, autoflush=False, bind=engine2)
    storage_dst = LocalStorageProvider(str(tmp_path / "dst"), signing_secret="x" * 32)

    with sf2() as db2:
        restored = restore_snapshot_from_mongo(
            db2,
            Settings(app_secret_key="x" * 32, mongodb_uri="mongodb+srv://fake", mongodb_db_name="jobpilot_ai"),
            storage=storage_dst,
            mongo_client=FakeMongoClient(),
        )
        assert restored["restored"] is True
        assert restored["restored_resumes"] == 1
        assert storage_dst.read_bytes("resumes/v1.pdf") == b"%PDF-1.4 resume-content"
    engine2.dispose()
