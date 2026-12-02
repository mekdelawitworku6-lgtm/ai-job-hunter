"""Tests for PDF/DOCX CV upload, profile editing, settings validation, and tenant isolation."""

from io import BytesIO
from pathlib import Path

import docx
import fitz
from httpx import AsyncClient


def _make_pdf_bytes(text: str) -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_textbox(fitz.Rect(50, 50, 540, 750), text)
    return doc.tobytes()


def _make_docx_bytes(text: str) -> bytes:
    document = docx.Document()
    document.add_paragraph(text)
    buf = BytesIO()
    document.save(buf)
    return buf.getvalue()


async def _register_user(client: AsyncClient, admin_headers: dict[str, str], email: str) -> dict[str, str]:
    inv = await client.post(
        "/api/v1/admin/invitations",
        headers=admin_headers,
        json={"email": email, "role": "user"},
    )
    code = inv.json()["code"]
    acc = await client.post(
        "/api/v1/auth/accept-invite",
        json={
            "code": code,
            "email": email,
            "full_name": email.split("@")[0],
            "password": "UserPassword123!",
        },
    )
    return {"Authorization": f"Bearer {acc.json()['access_token']}"}


async def test_cv_upload_pdf_docx_edit_and_cross_user_isolation(client: AsyncClient) -> None:
    boot = await client.post(
        "/api/v1/auth/bootstrap",
        json={
            "email": "owner@example.com",
            "full_name": "Owner",
            "password": "StrongPassword123!",
        },
    )
    admin_headers = {"Authorization": f"Bearer {boot.json()['access_token']}"}

    alice_headers = await _register_user(client, admin_headers, "alice@example.com")
    bob_headers = await _register_user(client, admin_headers, "bob@example.com")

    # 1. Alice uploads a PDF CV
    pdf_bytes = _make_pdf_bytes(
        "Senior Backend Engineer with 4 years experience. "
        "BSc in Computer Science. Skills: Python, FastAPI, PostgreSQL, Docker, Git."
    )
    upload_pdf = await client.post(
        "/api/v1/cv/upload",
        headers=alice_headers,
        files={"file": ("alice_cv.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload_pdf.status_code == 201
    body = upload_pdf.json()
    doc_id = body["document"]["id"]
    assert body["document"]["version"] == 1
    assert body["profile"]["experience_years"] == 4
    assert body["profile"]["education_level"] == "bachelor"
    assert {"Python", "FastAPI", "PostgreSQL", "Docker", "Git"} <= set(body["profile"]["skills"])

    # 2. Alice edits her profile & settings
    edit_profile = await client.put(
        "/api/v1/cv/profile",
        headers=alice_headers,
        json={
            "target_role": "Backend Python Developer",
            "skills": ["Python", "FastAPI", "PostgreSQL", "Alembic"],
            "score_threshold": 75,
        },
    )
    assert edit_profile.status_code == 200
    assert edit_profile.json()["target_role"] == "Backend Python Developer"
    assert edit_profile.json()["score_threshold"] == 75
    assert set(edit_profile.json()["skills"]) == {"Python", "FastAPI", "PostgreSQL", "Alembic"}

    # Weights must sum to 100
    bad_weights = await client.put(
        "/api/v1/settings",
        headers=alice_headers,
        json={"score_weights": {"skills": 50, "experience": 20, "education": 15, "location": 15, "role": 10}},
    )
    assert bad_weights.status_code == 422

    # 3. Cross-user isolation: Bob cannot see, download, or delete Alice's CV or profile
    bob_docs = await client.get("/api/v1/cv/documents", headers=bob_headers)
    assert bob_docs.status_code == 200
    assert bob_docs.json() == []

    bob_profile = await client.get("/api/v1/cv/profile", headers=bob_headers)
    assert bob_profile.status_code == 404

    bob_download = await client.get(f"/api/v1/cv/documents/{doc_id}/download", headers=bob_headers)
    assert bob_download.status_code == 404

    bob_delete = await client.delete(f"/api/v1/cv/documents/{doc_id}", headers=bob_headers)
    assert bob_delete.status_code == 404

    # 4. Bob uploads a DOCX CV for an Accounting profile
    docx_bytes = _make_docx_bytes(
        "Accountant with Master degree and 6 years experience in IFRS, QuickBooks, and Excel."
    )
    upload_docx = await client.post(
        "/api/v1/cv/upload",
        headers=bob_headers,
        files={
            "file": (
                "bob_cv.docx",
                docx_bytes,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert upload_docx.status_code == 201
    bob_body = upload_docx.json()
    assert bob_body["profile"]["education_level"] == "master"
    assert bob_body["profile"]["experience_years"] == 6
    assert {"IFRS", "QuickBooks", "Excel"} <= set(bob_body["profile"]["skills"])

    # 5. Alice can download her own CV and delete her account (removing private file)
    alice_download = await client.get(f"/api/v1/cv/documents/{doc_id}/download", headers=alice_headers)
    assert alice_download.status_code == 200
    assert alice_download.content == pdf_bytes

    from app.core.config import settings

    stored_files = list(Path(settings.cv_storage_dir).rglob("*.pdf"))
    assert len(stored_files) == 1

    del_me = await client.delete("/api/v1/auth/me", headers=alice_headers)
    assert del_me.status_code == 204
    assert list(Path(settings.cv_storage_dir).rglob("*.pdf")) == []
