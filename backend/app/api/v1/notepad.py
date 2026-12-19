"""Advanced LifeOS Notepad API: unlimited notes, folders, autosave, version history, individual reminders, AI tools, and export."""

import io
import os
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import get_current_user
from app.models.reminders import Reminder, ReminderSchedule
from app.models.tasks import Attachment, Note, NoteFolder, Task
from app.models.user import User, UserSettings
from app.services.reminder_engine import compute_initial_trigger, sync_reminder_schedule

router = APIRouter(prefix="/notepad", tags=["Notepad"])
settings = get_settings()


class FolderCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    parent_id: Optional[str] = None
    color: str = "#6366f1"


class FolderUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    parent_id: Optional[str] = None
    color: Optional[str] = None


class NotepadNoteCreate(BaseModel):
    title: str = Field(default="Untitled Note", max_length=250)
    content: str = ""
    content_html: str = ""
    editor_mode: str = "rich"
    folder_id: Optional[str] = None
    study_topic_id: Optional[str] = None
    tags: List[str] = Field(default_factory=list)
    is_pinned: bool = False
    is_favorite: bool = False
    is_quick_draft: bool = True


class NotepadNoteUpdate(BaseModel):
    title: Optional[str] = None
    content: Optional[str] = None
    content_html: Optional[str] = None
    editor_mode: Optional[str] = None
    folder_id: Optional[str] = None
    tags: Optional[List[str]] = None
    is_pinned: Optional[bool] = None
    is_favorite: Optional[bool] = None
    is_archived: Optional[bool] = None
    is_quick_draft: Optional[bool] = None
    save_snapshot: bool = False


class NoteReminderConfig(BaseModel):
    enabled: bool = False
    reminder_date: str  # YYYY-MM-DD
    exact_time: str  # HH:MM
    repeat_interval_type: str = "none"  # none|minutes|hours|daily|weekly|monthly|custom
    repeat_interval_value: int = Field(default=0, ge=0, le=10080)
    repeat_frequency_limit: Optional[int] = Field(default=None, ge=1, le=500)
    end_date: Optional[str] = None
    notification_sound: str = "chime"
    snooze_duration_minutes: int = Field(default=10, ge=1, le=240)


class NoteAIRequest(BaseModel):
    action: str  # summarize | improve | grammar | extract_points | checklist | explain | suggest_tasks | suggest_study_plan


def _strip_html(html: str) -> str:
    return re.sub(r"<[^>]+>", " ", html or "").strip()


def _compute_counts(content: str, content_html: str) -> tuple[int, int]:
    plain = content.strip() or _strip_html(content_html)
    words = len(re.findall(r"\S+", plain))
    chars = len(plain)
    return words, chars


def _note_to_dict(db: Session, note: Note) -> dict:
    rem = (
        db.query(Reminder)
        .filter(Reminder.note_id == note.id, Reminder.user_id == note.user_id, Reminder.deleted_at.is_(None))
        .first()
    )
    atts = db.query(Attachment).filter(Attachment.note_id == note.id, Attachment.user_id == note.user_id).all()
    return {
        "id": note.id,
        "folder_id": note.folder_id,
        "study_topic_id": note.study_topic_id,
        "title": note.title,
        "content": note.content,
        "content_html": note.content_html,
        "editor_mode": note.editor_mode,
        "tags": note.tags or [],
        "is_pinned": note.is_pinned,
        "is_favorite": note.is_favorite,
        "is_archived": note.is_archived,
        "is_quick_draft": note.is_quick_draft,
        "word_count": note.word_count,
        "char_count": note.char_count,
        "version_history": note.version_history or [],
        "deleted_at": note.deleted_at,
        "created_at": note.created_at,
        "updated_at": note.updated_at,
        "reminder": {
            "id": rem.id,
            "enabled": bool(rem.is_active and not rem.is_completed),
            "reminder_date": rem.reminder_date,
            "exact_time": rem.exact_time,
            "repeat_interval_type": rem.repeat_interval_type,
            "repeat_interval_value": rem.repeat_interval_value,
            "repeat_frequency_limit": rem.repeat_frequency_limit,
            "notification_sound": rem.notification_sound,
            "snooze_duration_minutes": rem.snooze_duration_minutes,
        }
        if rem
        else None,
        "attachments": [{"id": a.id, "file_name": a.file_name, "size_bytes": a.size_bytes} for a in atts],
    }


# --- Folders ---
@router.get("/folders")
def list_folders(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return (
        db.query(NoteFolder)
        .filter(NoteFolder.user_id == current_user.id)
        .order_by(NoteFolder.name.asc())
        .all()
    )


@router.post("/folders", status_code=201)
def create_folder(payload: FolderCreate, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    folder = NoteFolder(
        user_id=current_user.id,
        name=payload.name.strip(),
        parent_id=payload.parent_id,
        color=payload.color,
    )
    db.add(folder)
    db.commit()
    db.refresh(folder)
    return folder


@router.patch("/folders/{folder_id}")
def update_folder(
    folder_id: str,
    payload: FolderUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    folder = db.query(NoteFolder).filter(NoteFolder.id == folder_id, NoteFolder.user_id == current_user.id).first()
    if not folder:
        raise HTTPException(status_code=404, detail="Folder not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(folder, k, v)
    db.commit()
    db.refresh(folder)
    return folder


@router.delete("/folders/{folder_id}")
def delete_folder(
    folder_id: str,
    move_to_folder_id: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Delete folder WITHOUT deleting notes; moves notes to target folder or root."""
    folder = db.query(NoteFolder).filter(NoteFolder.id == folder_id, NoteFolder.user_id == current_user.id).first()
    if not folder:
        raise HTTPException(status_code=404, detail="Folder not found")
    db.query(Note).filter(Note.folder_id == folder.id, Note.user_id == current_user.id).update(
        {"folder_id": move_to_folder_id}
    )
    db.query(NoteFolder).filter(NoteFolder.parent_id == folder.id, NoteFolder.user_id == current_user.id).update(
        {"parent_id": folder.parent_id}
    )
    db.delete(folder)
    db.commit()
    return {"message": "Folder deleted and notes preserved."}


# --- Notes CRUD, Search, Duplicate, Restore ---
@router.get("/notes")
def list_notepad_notes(
    filter_view: str = "all",  # all | recent | pinned | favorites | archived | trash
    folder_id: Optional[str] = None,
    tag: Optional[str] = None,
    search: Optional[str] = None,
    created_after: Optional[str] = None,
    updated_after: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Note).filter(Note.user_id == current_user.id)
    if filter_view == "trash":
        q = q.filter(Note.deleted_at.isnot(None))
    else:
        q = q.filter(Note.deleted_at.is_(None))
        if filter_view == "archived":
            q = q.filter(Note.is_archived == True)  # noqa: E712
        else:
            q = q.filter(Note.is_archived == False)  # noqa: E712
        if filter_view == "pinned":
            q = q.filter(Note.is_pinned == True)  # noqa: E712
        elif filter_view == "favorites":
            q = q.filter(Note.is_favorite == True)  # noqa: E712

    if folder_id:
        q = q.filter(Note.folder_id == folder_id)
    if search:
        pat = f"%{search.strip()}%"
        q = q.filter(or_(Note.title.ilike(pat), Note.content.ilike(pat)))
    if created_after:
        try:
            dt = datetime.fromisoformat(created_after)
            q = q.filter(Note.created_at >= dt)
        except ValueError:
            pass
    if updated_after:
        try:
            dt = datetime.fromisoformat(updated_after)
            q = q.filter(Note.updated_at >= dt)
        except ValueError:
            pass

    rows = q.order_by(Note.is_pinned.desc(), Note.updated_at.desc()).all()
    if tag:
        rows = [r for r in rows if tag.lower() in [t.lower() for t in (r.tags or [])]]
    return [_note_to_dict(db, r) for r in rows]


@router.get("/notes/duplicates")
def detect_duplicate_notes(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Detect notes with duplicate normalized titles or identical non-empty content."""
    notes = (
        db.query(Note)
        .filter(Note.user_id == current_user.id, Note.deleted_at.is_(None))
        .order_by(Note.updated_at.desc())
        .all()
    )
    by_title: dict[str, list[dict]] = {}
    by_content: dict[str, list[dict]] = {}
    for n in notes:
        t_key = re.sub(r"\s*\(copy\)$", "", (n.title or "").strip().lower())
        if t_key and t_key != "untitled note":
            by_title.setdefault(t_key, []).append({"id": n.id, "title": n.title, "updated_at": n.updated_at})
        c_key = (n.content or "").strip().lower()
        if len(c_key) >= 12:
            by_content.setdefault(c_key, []).append({"id": n.id, "title": n.title, "updated_at": n.updated_at})

    groups = []
    seen_ids: set[tuple[str, ...]] = set()
    for reason, mapping in [("Matching title", by_title), ("Identical content", by_content)]:
        for _, items in mapping.items():
            if len(items) > 1:
                sig = tuple(sorted(i["id"] for i in items))
                if sig not in seen_ids:
                    seen_ids.add(sig)
                    groups.append({"reason": reason, "notes": items})
    return {"duplicate_groups": groups}


@router.post("/notes", status_code=201)
def create_notepad_note(
    payload: NotepadNoteCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Create a new note. Individual reminder is OFF by default."""
    wc, cc = _compute_counts(payload.content, payload.content_html)
    note = Note(
        user_id=current_user.id,
        title=payload.title.strip() or "Untitled Note",
        content=payload.content,
        content_html=payload.content_html,
        editor_mode=payload.editor_mode,
        folder_id=payload.folder_id,
        study_topic_id=payload.study_topic_id,
        tags=payload.tags,
        is_pinned=payload.is_pinned,
        is_favorite=payload.is_favorite,
        is_quick_draft=payload.is_quick_draft,
        word_count=wc,
        char_count=cc,
    )
    db.add(note)
    db.commit()
    db.refresh(note)
    return _note_to_dict(db, note)


@router.patch("/notes/{note_id}")
def update_notepad_note(
    note_id: str,
    payload: NotepadNoteUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    note = db.query(Note).filter(Note.id == note_id, Note.user_id == current_user.id).first()
    if not note:
        raise HTTPException(status_code=404, detail="Note not found")

    updates = payload.model_dump(exclude_unset=True, exclude={"save_snapshot"})
    if payload.save_snapshot and (note.content or note.title):
        hist = list(note.version_history or [])
        hist.insert(0, {"saved_at": datetime.now(timezone.utc).isoformat(), "title": note.title, "content": note.content[:4000]})
        note.version_history = hist[:20]

    for k, v in updates.items():
        setattr(note, k, v)

    wc, cc = _compute_counts(note.content, note.content_html)
    note.word_count = wc
    note.char_count = cc
    current_user.sync_version += 1
    db.commit()
    db.refresh(note)
    return _note_to_dict(db, note)


@router.post("/notes/{note_id}/duplicate", status_code=201)
def duplicate_notepad_note(
    note_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    orig = db.query(Note).filter(Note.id == note_id, Note.user_id == current_user.id).first()
    if not orig:
        raise HTTPException(status_code=404, detail="Note not found")
    dup = Note(
        user_id=current_user.id,
        folder_id=orig.folder_id,
        study_topic_id=orig.study_topic_id,
        title=f"{orig.title} (Copy)",
        content=orig.content,
        content_html=orig.content_html,
        editor_mode=orig.editor_mode,
        tags=list(orig.tags or []),
        word_count=orig.word_count,
        char_count=orig.char_count,
    )
    db.add(dup)
    db.commit()
    db.refresh(dup)
    return _note_to_dict(db, dup)


@router.delete("/notes/{note_id}")
def delete_notepad_note(
    note_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    note = db.query(Note).filter(Note.id == note_id, Note.user_id == current_user.id).first()
    if not note:
        raise HTTPException(status_code=404, detail="Note not found")
    note.deleted_at = datetime.now(timezone.utc)
    # Cancel any linked note reminder
    rems = db.query(Reminder).filter(Reminder.note_id == note.id, Reminder.user_id == current_user.id).all()
    for r in rems:
        r.is_active = False
        r.next_trigger_at = None
        db.query(ReminderSchedule).filter(ReminderSchedule.reminder_id == r.id, ReminderSchedule.status == "pending").update(
            {"status": "cancelled"}
        )
    db.commit()
    return {"message": "Note moved to Recycle Bin."}


@router.post("/notes/{note_id}/restore")
def restore_notepad_note(
    note_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    note = db.query(Note).filter(Note.id == note_id, Note.user_id == current_user.id).first()
    if not note:
        raise HTTPException(status_code=404, detail="Note not found")
    note.deleted_at = None
    db.commit()
    db.refresh(note)
    return _note_to_dict(db, note)


class RestoreVersionRequest(BaseModel):
    index: int = Field(..., ge=0)


@router.post("/notes/{note_id}/restore-version")
def restore_note_version(
    note_id: str,
    payload: RestoreVersionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    note = db.query(Note).filter(Note.id == note_id, Note.user_id == current_user.id).first()
    if not note:
        raise HTTPException(status_code=404, detail="Note not found")
    hist = list(note.version_history or [])
    if payload.index >= len(hist):
        raise HTTPException(status_code=404, detail="Version snapshot not found")
    snap = hist[payload.index]
    hist.insert(0, {"saved_at": datetime.now(timezone.utc).isoformat(), "title": note.title, "content": note.content[:4000]})
    note.version_history = hist[:20]
    note.title = snap.get("title", note.title)
    note.content = snap.get("content", note.content)
    note.content_html = note.content.replace("\n", "<br/>")
    wc, cc = _compute_counts(note.content, note.content_html)
    note.word_count = wc
    note.char_count = cc
    db.commit()
    db.refresh(note)
    return _note_to_dict(db, note)


# --- Individual Note Reminder (OFF by default) ---
@router.put("/notes/{note_id}/reminder")
def configure_note_reminder(
    note_id: str,
    payload: NoteReminderConfig,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Enable, configure, or disable an independent reminder for this specific note only."""
    note = db.query(Note).filter(Note.id == note_id, Note.user_id == current_user.id, Note.deleted_at.is_(None)).first()
    if not note:
        raise HTTPException(status_code=404, detail="Note not found")

    uset = db.query(UserSettings).filter(UserSettings.user_id == current_user.id).first()
    tz_name = uset.timezone if uset else "UTC"

    rem = db.query(Reminder).filter(Reminder.note_id == note.id, Reminder.user_id == current_user.id, Reminder.deleted_at.is_(None)).first()
    if not payload.enabled:
        if rem:
            rem.is_active = False
            rem.next_trigger_at = None
            db.query(ReminderSchedule).filter(
                ReminderSchedule.reminder_id == rem.id, ReminderSchedule.status == "pending"
            ).update({"status": "cancelled"})
            db.commit()
        return {"enabled": False, "note_id": note.id}

    if not rem:
        rem = Reminder(
            user_id=current_user.id,
            note_id=note.id,
            title=f"Note Reminder: {note.title}",
            description=note.content[:200],
            reminder_date=payload.reminder_date,
            exact_time=payload.exact_time,
            repeat_interval_type=payload.repeat_interval_type,
            repeat_interval_value=payload.repeat_interval_value,
            repeat_frequency_limit=payload.repeat_frequency_limit,
            notification_sound=payload.notification_sound,
            snooze_duration_minutes=payload.snooze_duration_minutes,
            auto_repeat=payload.repeat_interval_type != "none",
            is_active=True,
            is_completed=False,
            timezone=tz_name,
        )
        db.add(rem)
    else:
        rem.title = f"Note Reminder: {note.title}"
        rem.reminder_date = payload.reminder_date
        rem.exact_time = payload.exact_time
        rem.repeat_interval_type = payload.repeat_interval_type
        rem.repeat_interval_value = payload.repeat_interval_value
        rem.repeat_frequency_limit = payload.repeat_frequency_limit
        rem.notification_sound = payload.notification_sound
        rem.snooze_duration_minutes = payload.snooze_duration_minutes
        rem.auto_repeat = payload.repeat_interval_type != "none"
        rem.is_active = True
        rem.is_completed = False
        rem.timezone = tz_name

    rem.next_trigger_at = compute_initial_trigger(rem)
    db.flush()
    sync_reminder_schedule(db, rem)
    db.commit()
    return _note_to_dict(db, note)["reminder"]


@router.delete("/notes/{note_id}/reminder")
def delete_note_reminder(
    note_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rem = db.query(Reminder).filter(Reminder.note_id == note_id, Reminder.user_id == current_user.id).first()
    if rem:
        rem.deleted_at = datetime.now(timezone.utc)
        rem.is_active = False
        db.query(ReminderSchedule).filter(
            ReminderSchedule.reminder_id == rem.id, ReminderSchedule.status == "pending"
        ).update({"status": "cancelled"})
        db.commit()
    return {"message": "Note reminder deleted."}


# --- AI Note Assistant (Suggestions only, never overwrites original note) ---
@router.post("/notes/{note_id}/ai")
def ai_note_assistant(
    note_id: str,
    payload: NoteAIRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    note = db.query(Note).filter(Note.id == note_id, Note.user_id == current_user.id).first()
    if not note:
        raise HTTPException(status_code=404, detail="Note not found")

    plain = note.content.strip() or _strip_html(note.content_html)
    lines = [l.strip(" -•*\t") for l in plain.splitlines() if l.strip()]
    action = payload.action.lower()

    if action == "summarize":
        summary = " ".join(lines[:4])[:450] or "Note is currently empty."
        return {"action": action, "suggestion": f"Summary of '{note.title}':\n{summary}", "requires_approval": True}

    if action == "extract_points":
        pts = [f"• {l}" for l in lines[:10]]
        return {"action": action, "suggestion": "\n".join(pts) or "• No key points found.", "requires_approval": True}

    if action == "checklist":
        chk = [f"[ ] {l}" for l in lines[:15]]
        return {"action": action, "suggestion": "\n".join(chk) or "[ ] Review note", "requires_approval": True}

    if action in {"improve", "grammar"}:
        cleaned = "\n".join(l[0].upper() + l[1:] if l else l for l in lines)
        return {"action": action, "suggestion": cleaned, "requires_approval": True}

    if action == "explain":
        return {
            "action": action,
            "suggestion": f"Concept Breakdown for '{note.title}':\n" + "\n".join(f"- {l}: Break down core definition, example, and practice." for l in lines[:5]),
            "requires_approval": True,
        }

    if action == "suggest_tasks":
        existing_titles = {t.title.lower() for t in db.query(Task).filter(Task.user_id == current_user.id, Task.deleted_at.is_(None)).all()}
        suggested = [
            {"title": l[:200], "priority": "medium", "estimated_minutes": 30, "already_exists": l.lower() in existing_titles}
            for l in lines[:12]
        ]
        return {"action": action, "suggested_tasks": suggested, "requires_approval": True}

    if action == "suggest_study_plan":
        return {
            "action": action,
            "proposed_plan": {"title": note.title, "raw_content": plain},
            "requires_approval": True,
        }

    raise HTTPException(status_code=400, detail="Unsupported AI note action")


# --- Attachments, Import & Export (TXT, MD, PDF, DOCX) ---
@router.post("/notes/{note_id}/attachments")
async def upload_note_attachment(
    note_id: str,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    note = db.query(Note).filter(Note.id == note_id, Note.user_id == current_user.id).first()
    if not note:
        raise HTTPException(status_code=404, detail="Note not found")
    raw = await file.read()
    user_dir = Path(settings.LIFEOS_UPLOAD_DIR) / current_user.id / "notes"
    user_dir.mkdir(parents=True, exist_ok=True)
    safe_name = os.path.basename(file.filename or "note-file.bin").replace("..", "")
    dest = user_dir / f"{uuid.uuid4()}_{safe_name}"
    dest.write_bytes(raw)
    att = Attachment(
        user_id=current_user.id,
        note_id=note.id,
        file_name=safe_name,
        mime_type=file.content_type or "application/octet-stream",
        size_bytes=len(raw),
        storage_path=str(dest),
    )
    db.add(att)
    db.commit()
    db.refresh(att)
    return {"id": att.id, "file_name": att.file_name, "size_bytes": att.size_bytes}


@router.get("/notes/{note_id}/export")
def export_note(
    note_id: str,
    format: str = "txt",
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    note = db.query(Note).filter(Note.id == note_id, Note.user_id == current_user.id).first()
    if not note:
        raise HTTPException(status_code=404, detail="Note not found")

    plain = note.content.strip() or _strip_html(note.content_html)
    fmt = format.lower()
    if fmt == "md":
        md = f"# {note.title}\n\n{plain}\n"
        return Response(content=md, media_type="text/markdown", headers={"Content-Disposition": f'attachment; filename="{note.title[:40]}.md"'})
    if fmt == "pdf":
        buf = io.BytesIO()
        c = canvas.Canvas(buf, pagesize=letter)
        y = letter[1] - 48
        c.setFont("Helvetica-Bold", 14)
        c.drawString(48, y, note.title[:70])
        y -= 24
        c.setFont("Helvetica", 10)
        for line in plain.splitlines():
            if y < 48:
                c.showPage()
                y = letter[1] - 48
            c.drawString(48, y, line[:95])
            y -= 14
        c.save()
        return Response(content=buf.getvalue(), media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{note.title[:40]}.pdf"'})
    if fmt == "docx":
        from docx import Document

        doc = Document()
        doc.add_heading(note.title, level=1)
        for line in plain.splitlines():
            doc.add_paragraph(line)
        buf = io.BytesIO()
        doc.save(buf)
        return Response(
            content=buf.getvalue(),
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={"Content-Disposition": f'attachment; filename="{note.title[:40]}.docx"'},
        )
    txt = f"{note.title}\n{'=' * len(note.title)}\n\n{plain}\n"
    return Response(content=txt, media_type="text/plain", headers={"Content-Disposition": f'attachment; filename="{note.title[:40]}.txt"'})


@router.post("/import", status_code=201)
async def import_note_file(
    file: UploadFile = File(...),
    folder_id: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    raw = await file.read()
    text = raw.decode("utf-8", errors="replace")
    title = Path(file.filename or "Imported Note").stem
    wc, cc = _compute_counts(text, "")
    note = Note(
        user_id=current_user.id,
        folder_id=folder_id,
        title=title[:250],
        content=text,
        editor_mode="markdown" if (file.filename or "").endswith(".md") else "rich",
        word_count=wc,
        char_count=cc,
    )
    db.add(note)
    db.commit()
    db.refresh(note)
    return _note_to_dict(db, note)
