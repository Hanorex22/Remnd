"""AI Study Breakdown Engine: Multi-format parsing, 5,000+ line chunked processing, and scheduling."""

import csv
import io
import json
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import httpx
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.study import AIGeneratedPlan, StudyPlan, StudySubject, StudyTopic
from app.models.user import UserSettings

logger = logging.getLogger("lifeos.study")
settings = get_settings()

SUBJECT_COLORS = [
    "#6366f1", "#10b981", "#f59e0b", "#ec4899", "#06b6d4", "#8b5cf6", "#ef4444", "#14b8a6"
]


def extract_text_from_upload(filename: str, content_bytes: bytes) -> Tuple[str, str]:
    """Validate and extract plain text from PDF, DOCX, TXT, CSV, or Markdown files."""
    lower = (filename or "notes.txt").lower()
    if lower.endswith(".pdf"):
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(content_bytes))
        pages = [page.extract_text() or "" for page in reader.pages]
        return "\n".join(pages).strip(), "pdf"
    elif lower.endswith(".docx"):
        from docx import Document

        doc = Document(io.BytesIO(content_bytes))
        lines = [p.text for p in doc.paragraphs if p.text.strip()]
        for table in doc.tables:
            for row in table.rows:
                row_txt = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                if row_txt:
                    lines.append(row_txt)
        return "\n".join(lines).strip(), "docx"
    elif lower.endswith(".csv"):
        decoded = content_bytes.decode("utf-8", errors="replace")
        reader = csv.reader(io.StringIO(decoded))
        lines = [" - ".join(col.strip() for col in row if col.strip()) for row in reader]
        return "\n".join(l for l in lines if l).strip(), "csv"
    elif lower.endswith(".md") or lower.endswith(".markdown"):
        return content_bytes.decode("utf-8", errors="replace").strip(), "md"
    elif lower.endswith(".txt"):
        return content_bytes.decode("utf-8", errors="replace").strip(), "txt"
    else:
        raise ValueError("Unsupported file format. Supported formats: PDF, DOCX, TXT, CSV, MD.")


def chunk_study_text(raw_text: str, max_lines_per_chunk: int = 180, max_chars_per_chunk: int = 9000) -> List[Dict[str, Any]]:
    """
    Split very large documents (5,000+ lines) into token-aware chunks while preserving
    the active subject/chapter heading context across chunk boundaries.
    """
    lines = raw_text.splitlines()
    chunks: List[Dict[str, Any]] = []
    cur_lines: List[str] = []
    cur_chars = 0
    active_subject = "Core Study Plan"
    active_chapter = "General"

    heading_re = re.compile(r"^(#{1,3}\s+.+|(?:Subject|Module|Unit|Course|Part)\s*[:\-]?\s*.+|[A-Z][A-Za-z0-9\s,&/+()-]{2,60}:)$")
    chapter_re = re.compile(r"^(#{2,4}\s+.+|(?:Chapter|Week|Lesson|Section|Topic)\s*\d*[:.\-]?\s*.+)$", re.IGNORECASE)

    for idx, line in enumerate(lines, start=1):
        stripped = line.strip()
        if stripped:
            if heading_re.match(stripped) and not stripped.startswith("-"):
                cand = stripped.lstrip("#").rstrip(":").strip()
                if len(cand) >= 2:
                    active_subject = cand[:180]
            elif chapter_re.match(stripped):
                active_chapter = stripped.lstrip("#").strip()[:200]

        cur_lines.append(line)
        cur_chars += len(line) + 1

        if len(cur_lines) >= max_lines_per_chunk or cur_chars >= max_chars_per_chunk:
            chunks.append(
                {
                    "chunk_index": len(chunks) + 1,
                    "context_subject": active_subject,
                    "context_chapter": active_chapter,
                    "text": "\n".join(cur_lines),
                    "end_line": idx,
                }
            )
            cur_lines = []
            cur_chars = 0

    if cur_lines:
        chunks.append(
            {
                "chunk_index": len(chunks) + 1,
                "context_subject": active_subject,
                "context_chapter": active_chapter,
                "text": "\n".join(cur_lines),
                "end_line": len(lines),
            }
        )
    return chunks or [{"chunk_index": 1, "context_subject": "Core Study Plan", "context_chapter": "General", "text": raw_text, "end_line": len(lines)}]


def _classify_topic(title: str) -> Tuple[str, str, int]:
    """Infer topic_type, difficulty, and estimated_minutes from topic wording."""
    low = title.lower()
    if any(w in low for w in ["project", "capstone", "build ", "application", "app"]):
        return "project", "hard", 90
    if any(w in low for w in ["assignment", "homework", "deliverable", "submission"]):
        return "assignment", "medium", 60
    if any(w in low for w in ["quiz", "test", "exam", "assessment", "mock"]):
        return "practice_test", "hard", 50
    if any(w in low for w in ["revise", "revision", "review", "recap", "flashcard"]):
        return "revision", "easy", 35
    if any(w in low for w in ["exercise", "practice", "lab", "problem", "drill", "coding"]):
        return "exercise", "medium", 45
    if any(w in low for w in ["oop", "object-oriented", "dynamic programming", "recursion", "machine learning", "neural", "concurrency", "async"]):
        return "lesson", "hard", 60
    return "lesson", "medium", 45


def _deterministic_parse_chunk(chunk: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    Deterministic, zero-loss structural parser that converts raw outlines, bullet lists,
    numbered lines, CSV rows, and prose headings into structured topics with dependencies.
    """
    items: List[Dict[str, Any]] = []
    current_subject = chunk["context_subject"]
    current_chapter = chunk["context_chapter"]
    prev_title: Optional[str] = None

    for raw_line in chunk["text"].splitlines():
        line = raw_line.strip()
        if not line:
            continue

        # Detect Markdown headings or explicit Subject/Learn headers
        if line.startswith("#"):
            hashes = len(line) - len(line.lstrip("#"))
            text = line.lstrip("#").strip()
            if not text:
                continue
            if hashes == 1:
                current_subject = text[:180]
                current_chapter = "Core Concepts"
            else:
                current_chapter = text[:200]
            continue

        if line.endswith(":") and not line.startswith(("-", "*", "•")) and len(line) < 90:
            header = line[:-1].strip()
            if header.lower().startswith("learn "):
                current_subject = header[6:].strip() or header
            elif len(items) == 0 or any(k in header.lower() for k in ["subject", "course", "module", "track", "learn"]):
                current_subject = header
            else:
                current_chapter = header
            continue

        # Clean bullet/numbered prefixes
        cleaned = re.sub(r"^([-*•]+|\d+[.)\]])\s*", "", line).strip()
        if not cleaned or len(cleaned) < 2:
            continue

        # Support comma/semicolon-separated dense lines if short phrases
        subtopics: List[str] = []
        if ":" in cleaned and not cleaned.lower().startswith("http"):
            head, tail = cleaned.split(":", 1)
            if len(head) < 60 and len(tail) > 3:
                cleaned = head.strip()
                subtopics = [s.strip() for s in re.split(r"[;,]", tail) if s.strip()][:8]

        topic_type, difficulty, est_mins = _classify_topic(cleaned)
        deps = [prev_title] if prev_title and topic_type in {"exercise", "project", "assignment"} else []

        items.append(
            {
                "subject": current_subject,
                "chapter": current_chapter,
                "title": cleaned[:280],
                "subtopics": subtopics,
                "dependencies": deps,
                "topic_type": topic_type,
                "difficulty": difficulty,
                "estimated_minutes": est_mins,
            }
        )
        prev_title = cleaned[:280]

    return items


async def _llm_parse_chunk(
    chunk: Dict[str, Any],
    provider: str,
    model: str,
    custom_base_url: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Call configured OpenAI / Gemini / OpenAI-compatible LLM with retries and strict JSON output."""
    prompt = (
        "Extract EVERY study topic, subtopic, practical exercise, assignment, project, and revision item "
        "from the following study plan chunk WITHOUT summarizing or dropping any item.\n"
        f"Active Context Subject: {chunk['context_subject']}\n"
        f"Active Context Chapter: {chunk['context_chapter']}\n"
        "Return ONLY valid JSON array of objects with keys: "
        'subject, chapter, title, subtopics (list of strings), dependencies (list of strings), '
        'topic_type (lesson|exercise|revision|assignment|project|practice_test), '
        'difficulty (easy|medium|hard), estimated_minutes (int).\n\n'
        f"CONTENT:\n{chunk['text']}"
    )

    if provider in {"openai", "openai_compatible"} and settings.OPENAI_API_KEY:
        base_url = (custom_base_url or settings.OPENAI_BASE_URL).rstrip("/")
        async with httpx.AsyncClient(timeout=45.0) as client:
            resp = await client.post(
                f"{base_url}/chat/completions",
                headers={"Authorization": f"Bearer {settings.OPENAI_API_KEY}"},
                json={
                    "model": model or settings.OPENAI_MODEL,
                    "messages": [
                        {"role": "system", "content": "You are a precise curriculum parser. Output JSON only."},
                        {"role": "user", "content": prompt},
                    ],
                    "temperature": 0.1,
                },
            )
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"]
            match = re.search(r"\[.*\]", content, re.DOTALL)
            if match:
                parsed = json.loads(match.group(0))
                if isinstance(parsed, list) and parsed:
                    return parsed

    elif provider == "gemini" and settings.GEMINI_API_KEY:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model or settings.GEMINI_MODEL}:generateContent"
        async with httpx.AsyncClient(timeout=45.0) as client:
            resp = await client.post(
                url,
                params={"key": settings.GEMINI_API_KEY},
                json={"contents": [{"parts": [{"text": prompt}]}]},
            )
            resp.raise_for_status()
            text_out = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
            match = re.search(r"\[.*\]", text_out, re.DOTALL)
            if match:
                parsed = json.loads(match.group(0))
                if isinstance(parsed, list) and parsed:
                    return parsed

    return _deterministic_parse_chunk(chunk)


def _deduplicate_and_recover_missing(
    extracted: List[Dict[str, Any]], raw_content: str
) -> Tuple[List[Dict[str, Any]], int, int]:
    """
    Remove exact duplicate topics while preserving distinct chapters/exercises, and detect
    any non-empty source lines missed by LLM parsing so nothing is silently discarded.
    """
    seen = set()
    unique_items: List[Dict[str, Any]] = []
    dups = 0
    for item in extracted:
        subj = (item.get("subject") or "Core Study Plan").strip()
        title = (item.get("title") or "").strip()
        if not title:
            continue
        key = (subj.lower(), title.lower())
        if key in seen:
            dups += 1
            continue
        seen.add(key)
        unique_items.append(item)

    # Missing-topic detection against original source lines
    existing_titles = {it["title"].lower() for it in unique_items}
    recovered = 0
    for line in raw_content.splitlines():
        cleaned = re.sub(r"^([-*•#]+|\d+[.)\]])\s*", "", line).strip().rstrip(":")
        if len(cleaned) < 3 or len(cleaned) > 200:
            continue
        if cleaned.lower() in existing_titles:
            continue
        # Only recover bullet/list items that weren't captured as headings or topics
        if line.lstrip().startswith(("-", "*", "•")) or re.match(r"^\d+[.)\]]\s+", line.lstrip()):
            if not any(cleaned.lower() in t for t in existing_titles):
                ttype, diff, mins = _classify_topic(cleaned)
                unique_items.append(
                    {
                        "subject": unique_items[-1]["subject"] if unique_items else "Core Study Plan",
                        "chapter": "Recovered Topics",
                        "title": cleaned,
                        "subtopics": [],
                        "dependencies": [],
                        "topic_type": ttype,
                        "difficulty": diff,
                        "estimated_minutes": mins,
                    }
                )
                existing_titles.add(cleaned.lower())
                recovered += 1

    # Add practical exercises and weekly revision blocks if pure theory list has none
    if unique_items and not any(it.get("topic_type") == "revision" for it in unique_items):
        # Insert periodic revision checkpoints every 6 topics
        enriched: List[Dict[str, Any]] = []
        for idx, it in enumerate(unique_items, start=1):
            enriched.append(it)
            if idx % 6 == 0:
                enriched.append(
                    {
                        "subject": it["subject"],
                        "chapter": it.get("chapter", "Revision"),
                        "title": f"Revision & Practice Assessment ({it['subject']} Part {idx // 6})",
                        "subtopics": [x["title"] for x in unique_items[max(0, idx - 6) : idx]],
                        "dependencies": [it["title"]],
                        "topic_type": "revision",
                        "difficulty": "medium",
                        "estimated_minutes": 45,
                    }
                )
        unique_items = enriched

    return unique_items, dups, recovered


def schedule_topics_into_calendar(plan: StudyPlan, topics: List[StudyTopic]) -> None:
    """
    Assign `scheduled_date`, `scheduled_start_time`, `week_number`, `day_number`,
    and `next_revision_date` respecting available_hours_per_day, study_days,
    preferred_study_times, break_duration_minutes, weekly_revision_days, and daily_task_limit.
    """
    try:
        start_dt = datetime.strptime(plan.start_date, "%Y-%m-%d").date()
    except ValueError:
        start_dt = datetime.now(timezone.utc).date()

    study_days = set(int(d) for d in (plan.study_days or [0, 1, 2, 3, 4, 5, 6]))
    if not study_days:
        study_days = {0, 1, 2, 3, 4, 5, 6}
    revision_days = set(int(d) for d in (plan.weekly_revision_days or []))
    daily_budget_mins = max(30, int(plan.available_hours_per_day * 60))
    daily_limit = max(1, int(plan.daily_task_limit or 5))
    preferred_times = plan.preferred_study_times or ["08:00"]
    break_mins = max(0, int(plan.break_duration_minutes or 10))

    cur_date = start_dt
    day_used_mins = 0
    day_task_count = 0
    study_day_index = 1

    # Advance to first allowed study day
    while cur_date.weekday() not in study_days:
        cur_date += timedelta(days=1)

    def _advance_day():
        nonlocal cur_date, day_used_mins, day_task_count, study_day_index
        cur_date += timedelta(days=1)
        while cur_date.weekday() not in study_days:
            cur_date += timedelta(days=1)
        day_used_mins = 0
        day_task_count = 0
        study_day_index += 1

    # Prioritize topics matching priority_subjects first while keeping dependency order
    priority_set = {s.lower() for s in (plan.priority_subjects or [])}

    for topic in topics:
        if topic.is_completed:
            continue

        est = max(15, int(topic.estimated_minutes or 45))

        # If current day is a designated revision day and topic is not revision, check if another topic fits or advance
        if revision_days and cur_date.weekday() in revision_days and topic.topic_type not in {"revision", "practice_test"}:
            # Allow if day has no tasks yet only when all days are revision days
            if len(study_days - revision_days) > 0:
                _advance_day()

        if day_task_count >= daily_limit or (day_used_mins > 0 and day_used_mins + est > daily_budget_mins):
            _advance_day()

        # Compute start time based on preferred_study_times[0] + accumulated minutes + breaks
        base_hhmm = preferred_times[0] if preferred_times else "08:00"
        try:
            bh, bm = [int(x) for x in base_hhmm.split(":")[:2]]
        except Exception:
            bh, bm = 8, 0
        slot_start = datetime.combine(cur_date, datetime.min.time()) + timedelta(hours=bh, minutes=bm + day_used_mins)

        topic.scheduled_date = cur_date.strftime("%Y-%m-%d")
        topic.scheduled_start_time = slot_start.strftime("%H:%M")
        topic.day_number = study_day_index
        topic.week_number = ((study_day_index - 1) // 7) + 1
        # Spaced revision suggestion (+3 days)
        topic.next_revision_date = (cur_date + timedelta(days=3)).strftime("%Y-%m-%d")

        day_used_mins += est + break_mins
        day_task_count += 1


async def process_and_generate_study_plan(
    db: Session,
    plan: StudyPlan,
    user_settings: Optional[UserSettings] = None,
) -> StudyPlan:
    """Run chunked AI/structural breakdown on `plan.raw_content` without altering `raw_content`."""
    provider = user_settings.ai_provider if user_settings else settings.AI_PROVIDER
    model = user_settings.ai_model if user_settings else settings.OPENAI_MODEL
    custom_url = user_settings.ai_custom_base_url if user_settings else None

    chunks = chunk_study_text(plan.raw_content)
    plan.total_chunks = len(chunks)
    plan.processed_chunks = 0
    plan.processing_status = "processing"
    plan.processing_progress = 5
    db.flush()

    all_extracted: List[Dict[str, Any]] = []
    for idx, chunk in enumerate(chunks, start=1):
        retries = 2
        chunk_items: List[Dict[str, Any]] = []
        while retries >= 0:
            try:
                chunk_items = await _llm_parse_chunk(chunk, provider, model, custom_url)
                break
            except Exception as exc:
                retries -= 1
                logger.warning("Chunk %s failed (%s), retries left: %s", idx, exc, retries)
                if retries < 0:
                    chunk_items = _deterministic_parse_chunk(chunk)
        all_extracted.extend(chunk_items)
        plan.processed_chunks = idx
        plan.processing_progress = min(90, int((idx / len(chunks)) * 85) + 5)
        db.flush()

    unique_items, dups_removed, recovered_count = _deduplicate_and_recover_missing(
        all_extracted, plan.raw_content
    )

    # Clear previous generated subjects/topics ONLY if regenerating (never touches plan.raw_content)
    db.query(StudyTopic).filter(StudyTopic.study_plan_id == plan.id).delete()
    db.query(StudySubject).filter(StudySubject.study_plan_id == plan.id).delete()
    db.flush()

    subjects_map: Dict[str, StudySubject] = {}
    created_topics: List[StudyTopic] = []
    priority_lower = {p.lower() for p in (plan.priority_subjects or [])}

    for pos, item in enumerate(unique_items):
        subj_name = item.get("subject") or "Core Study Plan"
        if subj_name not in subjects_map:
            subj = StudySubject(
                study_plan_id=plan.id,
                user_id=plan.user_id,
                name=subj_name[:200],
                color=SUBJECT_COLORS[len(subjects_map) % len(SUBJECT_COLORS)],
                priority="high" if subj_name.lower() in priority_lower else "medium",
                position=len(subjects_map),
            )
            db.add(subj)
            db.flush()
            subjects_map[subj_name] = subj

        subj = subjects_map[subj_name]
        topic = StudyTopic(
            study_plan_id=plan.id,
            subject_id=subj.id,
            user_id=plan.user_id,
            chapter=(item.get("chapter") or "General")[:250],
            title=(item.get("title") or "Study Topic")[:300],
            subtopics=item.get("subtopics") or [],
            dependencies=item.get("dependencies") or [],
            topic_type=item.get("topic_type") or "lesson",
            difficulty=item.get("difficulty") or "medium",
            estimated_minutes=max(10, int(item.get("estimated_minutes") or 45)),
            status="pending",
            position=pos,
        )
        db.add(topic)
        created_topics.append(topic)

    db.flush()
    schedule_topics_into_calendar(plan, created_topics)

    plan.processing_status = "completed"
    plan.processing_progress = 100

    db.add(
        AIGeneratedPlan(
            user_id=plan.user_id,
            study_plan_id=plan.id,
            provider=provider,
            model_name=model or "deterministic-outline-v1",
            chunk_count=len(chunks),
            input_chars=len(plan.raw_content),
            output_summary={"subjects": len(subjects_map), "topics": len(created_topics)},
            duplicates_removed=dups_removed,
            missing_topics_recovered=recovered_count,
        )
    )
    db.commit()
    db.refresh(plan)
    return plan


def export_study_plan_pdf(plan: StudyPlan, topics: List[StudyTopic]) -> bytes:
    """Generate a downloadable PDF report of the study plan and schedule."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    width, height = letter
    y = height - 48

    c.setFont("Helvetica-Bold", 16)
    c.drawString(48, y, f"LifeOS Study Plan: {plan.title[:65]}")
    y -= 20
    c.setFont("Helvetica", 10)
    c.drawString(48, y, f"Start Date: {plan.start_date}  |  Daily Hours: {plan.available_hours_per_day}h  |  Total Topics: {len(topics)}")
    y -= 24

    current_week = None
    for t in topics:
        if y < 60:
            c.showPage()
            y = height - 48
        if t.week_number != current_week:
            current_week = t.week_number
            c.setFont("Helvetica-Bold", 12)
            c.drawString(48, y, f"Week {current_week}")
            y -= 16
        c.setFont("Helvetica", 9.5)
        mark = "[DONE]" if t.is_completed else "[    ]"
        line = f"{mark} {t.scheduled_date or ''} {t.scheduled_start_time or ''} | Day {t.day_number}: {t.title[:70]} ({t.estimated_minutes}m)"
        c.drawString(58, y, line)
        y -= 14

    c.save()
    return buf.getvalue()


def export_study_plan_ics(plan: StudyPlan, topics: List[StudyTopic]) -> str:
    """Export study schedule as an iCalendar (.ics) file."""
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//LifeOS//Study Planner//EN",
        f"X-WR-CALNAME:{plan.title}",
    ]
    for t in topics:
        if not t.scheduled_date:
            continue
        hhmm = t.scheduled_start_time or "09:00"
        dt_start = datetime.strptime(f"{t.scheduled_date} {hhmm}", "%Y-%m-%d %H:%M")
        dt_end = dt_start + timedelta(minutes=t.estimated_minutes or 45)
        lines.extend(
            [
                "BEGIN:VEVENT",
                f"UID:lifeos-topic-{t.id}@lifeos.local",
                f"DTSTART:{dt_start.strftime('%Y%m%dT%H%M%S')}",
                f"DTEND:{dt_end.strftime('%Y%m%dT%H%M%S')}",
                f"SUMMARY:[Study] {t.title}",
                f"DESCRIPTION:Chapter: {t.chapter} | Type: {t.topic_type} | Duration: {t.estimated_minutes}m",
                "END:VEVENT",
            ]
        )
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines)
