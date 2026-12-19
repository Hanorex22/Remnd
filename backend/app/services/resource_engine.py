"""AI Study Resource & Learning Platform Recommendation Engine."""

import logging
from typing import Any, Dict, List, Optional

import httpx
from sqlalchemy.orm import Session

from app.models.study import StudyPlan, StudyResource, StudySubject, StudyTopic

logger = logging.getLogger("lifeos.resources")

# Curated, verified platform reference catalog (never invent fake URLs or certificates)
PLATFORM_CATALOG: List[Dict[str, Any]] = [
    {
        "keywords": ["react", "jsx", "component", "props", "hooks", "frontend", "next"],
        "platform_name": "React Official Docs",
        "url": "https://react.dev/learn",
        "resource_type": "documentation",
        "pricing_tier": "Completely Free",
        "level": "beginner",
    },
    {
        "keywords": ["react", "javascript", "html", "css", "web", "frontend", "node", "full stack"],
        "platform_name": "freeCodeCamp",
        "url": "https://www.freecodecamp.org/learn/",
        "resource_type": "course",
        "pricing_tier": "Completely Free",
        "level": "beginner",
    },
    {
        "keywords": ["javascript", "dom", "async", "array", "html", "css", "web", "fetch", "browser"],
        "platform_name": "MDN Web Docs",
        "url": "https://developer.mozilla.org/en-US/docs/Web/JavaScript",
        "resource_type": "documentation",
        "pricing_tier": "Completely Free",
        "level": "beginner",
    },
    {
        "keywords": ["full stack", "react", "node", "graphql", "typescript", "web"],
        "platform_name": "Full Stack Open",
        "url": "https://fullstackopen.com/en/",
        "resource_type": "course",
        "pricing_tier": "Completely Free",
        "level": "intermediate",
    },
    {
        "keywords": ["html", "css", "javascript", "ruby", "react", "web", "git"],
        "platform_name": "The Odin Project",
        "url": "https://www.theodinproject.com/",
        "resource_type": "course",
        "pricing_tier": "Completely Free",
        "level": "beginner",
    },
    {
        "keywords": ["python", "variable", "loop", "function", "list", "tuple", "dictionary", "oop", "file", "exception"],
        "platform_name": "Python Official Tutorial",
        "url": "https://docs.python.org/3/tutorial/",
        "resource_type": "documentation",
        "pricing_tier": "Completely Free",
        "level": "beginner",
    },
    {
        "keywords": ["python", "cs", "algorithm", "c", "sql", "programming", "computer science"],
        "platform_name": "Harvard CS50",
        "url": "https://cs50.harvard.edu/x/",
        "resource_type": "course",
        "pricing_tier": "Free Course",
        "level": "beginner",
    },
    {
        "keywords": ["python", "javascript", "java", "typescript", "rust", "go", "practice", "exercise"],
        "platform_name": "Exercism",
        "url": "https://exercism.org/",
        "resource_type": "practice",
        "pricing_tier": "Completely Free",
        "level": "beginner",
    },
    {
        "keywords": ["algorithm", "data structure", "array", "tree", "graph", "dynamic programming", "leetcode", "coding"],
        "platform_name": "LeetCode",
        "url": "https://leetcode.com/problemset/",
        "resource_type": "practice",
        "pricing_tier": "Freemium",
        "level": "intermediate",
    },
    {
        "keywords": ["sql", "python", "java", "algorithm", "coding", "interview"],
        "platform_name": "HackerRank",
        "url": "https://www.hackerrank.com/domains/tutorials/10-days-of-javascript",
        "resource_type": "practice",
        "pricing_tier": "Free with Optional Paid Features",
        "level": "beginner",
    },
    {
        "keywords": ["coding", "kata", "python", "javascript", "practice", "drill"],
        "platform_name": "Codewars",
        "url": "https://www.codewars.com/",
        "resource_type": "practice",
        "pricing_tier": "Freemium",
        "level": "intermediate",
    },
    {
        "keywords": ["math", "calculus", "linear algebra", "statistics", "probability", "physics", "biology"],
        "platform_name": "Khan Academy",
        "url": "https://www.khanacademy.org/",
        "resource_type": "course",
        "pricing_tier": "Completely Free",
        "level": "beginner",
    },
    {
        "keywords": ["machine learning", "ai", "math", "algorithms", "systems", "linear algebra", "mit"],
        "platform_name": "MIT OpenCourseWare",
        "url": "https://ocw.mit.edu/",
        "resource_type": "course",
        "pricing_tier": "Completely Free",
        "level": "advanced",
    },
    {
        "keywords": ["machine learning", "data science", "deep learning", "cloud", "coursera"],
        "platform_name": "Coursera (Audit Free)",
        "url": "https://www.coursera.org/",
        "resource_type": "course",
        "pricing_tier": "Free with Optional Paid Features",
        "level": "intermediate",
    },
    {
        "keywords": ["git", "github", "open source", "project", "repository"],
        "platform_name": "GitHub Skills",
        "url": "https://skills.github.com/",
        "resource_type": "tutorial",
        "pricing_tier": "Completely Free",
        "level": "beginner",
    },
    {
        "keywords": ["html", "css", "sql", "python", "javascript", "syntax"],
        "platform_name": "W3Schools",
        "url": "https://www.w3schools.com/",
        "resource_type": "tutorial",
        "pricing_tier": "Free with Optional Paid Features",
        "level": "beginner",
    },
]


def verify_url_accessible(url: str) -> tuple[bool, str]:
    """Check if an external URL is reachable without inventing availability."""
    try:
        with httpx.Client(timeout=4.0, follow_redirects=True) as client:
            resp = client.head(url)
            if resp.status_code < 400:
                return True, f"Verified accessible (HTTP {resp.status_code})"
            resp_get = client.get(url)
            if resp_get.status_code < 400:
                return True, f"Verified accessible (HTTP {resp_get.status_code})"
            return False, f"Link returned HTTP {resp_get.status_code} – needs verification"
    except Exception:
        return False, "Offline / unreachable during check – verify before opening"


def _build_topic_practice_and_tasks(topic_title: str, topic_type: str) -> tuple[str, str, str, List[Dict[str, Any]]]:
    low = topic_title.lower()
    if "array" in low or "list" in low:
        return (
            "Practice map(), filter(), reduce(), and indexing operations with small datasets.",
            f"Solve 5 hands-on exercises on {topic_title} and build a mini collection processor.",
            f"Confidently manipulate and transform data structures for {topic_title}.",
            [
                {"title": f"Read official docs for {topic_title}", "estimated_minutes": 20, "priority": "medium"},
                {"title": f"Solve 5 coding exercises on {topic_title}", "estimated_minutes": 35, "priority": "high"},
                {"title": f"Build a mini project applying {topic_title}", "estimated_minutes": 45, "priority": "medium"},
            ],
        )
    if "react" in low or "component" in low or "props" in low:
        return (
            f"Create a clean component sandbox demonstrating {topic_title} with reusable state/props.",
            f"Build a small interactive widget practicing {topic_title}.",
            f"Understand component composition and data flow for {topic_title}.",
            [
                {"title": f"Study React documentation for {topic_title}", "estimated_minutes": 25, "priority": "high"},
                {"title": f"Build a reusable component for {topic_title}", "estimated_minutes": 40, "priority": "high"},
                {"title": f"Write summary notes on {topic_title}", "estimated_minutes": 15, "priority": "low"},
            ],
        )
    return (
        f"Complete 3–5 practical exercises covering core concepts of {topic_title}.",
        f"Create a working mini-example or written summary demonstrating {topic_title} ({topic_type}).",
        f"Demonstrate practical mastery of {topic_title}.",
        [
            {"title": f"Review core concepts of {topic_title}", "estimated_minutes": 25, "priority": "medium"},
            {"title": f"Complete practice exercises for {topic_title}", "estimated_minutes": 35, "priority": "high"},
            {"title": f"Summarize key takeaways for {topic_title}", "estimated_minutes": 15, "priority": "low"},
        ],
    )


def recommend_resources_for_topic(
    topic: StudyTopic,
    subject_name: str,
    verify_live: bool = False,
    limit: int = 4,
    skill_level: Optional[str] = None,
    free_only: bool = False,
    exclude_urls: Optional[set[str]] = None,
) -> List[Dict[str, Any]]:
    """Match topic + subject against verified platform catalog and return 3–5 tailored resources."""
    haystack = f"{subject_name} {topic.chapter} {topic.title} {' '.join(topic.subtopics or [])}".lower()
    scored: List[tuple[int, Dict[str, Any]]] = []
    excluded = exclude_urls or set()

    for entry in PLATFORM_CATALOG:
        if entry["url"] in excluded:
            continue
        if free_only and "Free" not in entry["pricing_tier"]:
            continue
        hits = sum(1 for kw in entry["keywords"] if kw in haystack)
        if hits > 0:
            # Prefer completely free / documentation / skill-aligned matches
            bonus = 2 if entry["pricing_tier"] == "Completely Free" else 1
            if entry["resource_type"] == "documentation":
                bonus += 1
            if skill_level and entry.get("level") == skill_level:
                bonus += 2
            scored.append((hits * 3 + bonus, entry))

    scored.sort(key=lambda x: x[0], reverse=True)
    selected = [item[1] for item in scored[:limit]]

    # Fallback to general verified free learning platforms if topic is highly specialized
    if len(selected) < 3:
        defaults = [p for p in PLATFORM_CATALOG if p["url"] not in excluded and p["platform_name"] in {"Khan Academy", "MIT OpenCourseWare", "freeCodeCamp", "GitHub Skills", "Exercism"}]
        for d in defaults:
            if d not in selected:
                selected.append(d)
            if len(selected) >= 3:
                break

    practice, assignment, outcome, suggested_tasks = _build_topic_practice_and_tasks(topic.title, topic.topic_type)
    results: List[Dict[str, Any]] = []
    for plat in selected[:limit]:
        verified, note = (True, "Verified reference platform")
        if verify_live:
            verified, note = verify_url_accessible(plat["url"])
        results.append(
            {
                "title": f"{plat['platform_name']} – {topic.title}",
                "url": plat["url"],
                "platform_name": plat["platform_name"],
                "resource_type": plat["resource_type"],
                "pricing_tier": plat["pricing_tier"],
                "is_verified": verified,
                "verification_note": note,
                "estimated_minutes": max(20, min(60, topic.estimated_minutes)),
                "learning_objective": f"Understand and apply {topic.title} within {subject_name}.",
                "recommended_practice": practice,
                "suggested_assignment": assignment,
                "expected_outcome": outcome,
                "suggested_tasks": suggested_tasks,
            }
        )
    return results


def generate_resources_for_study_plan(
    db: Session,
    plan: StudyPlan,
    verify_live: bool = False,
    max_topics: int = 60,
    skill_level: Optional[str] = None,
    free_only: bool = False,
) -> int:
    """Attach topic-specific StudyResource rows for topics in a study plan."""
    subjects = {
        s.id: s.name
        for s in db.query(StudySubject)
        .filter(StudySubject.study_plan_id == plan.id, StudySubject.deleted_at.is_(None))
        .all()
    }
    topics = (
        db.query(StudyTopic)
        .filter(StudyTopic.study_plan_id == plan.id, StudyTopic.deleted_at.is_(None))
        .order_by(StudyTopic.position.asc())
        .limit(max_topics)
        .all()
    )

    created = 0
    for topic in topics:
        existing = (
            db.query(StudyResource)
            .filter(StudyResource.study_topic_id == topic.id, StudyResource.user_id == plan.user_id)
            .count()
        )
        if existing > 0:
            continue
        subj_name = subjects.get(topic.subject_id, "Study")
        recs = recommend_resources_for_topic(
            topic,
            subj_name,
            verify_live=verify_live,
            limit=3,
            skill_level=skill_level,
            free_only=free_only,
        )
        for rec in recs:
            db.add(
                StudyResource(
                    user_id=plan.user_id,
                    study_plan_id=plan.id,
                    study_topic_id=topic.id,
                    scheduled_date=topic.scheduled_date,
                    **rec,
                )
            )
            created += 1
    db.commit()
    return created
