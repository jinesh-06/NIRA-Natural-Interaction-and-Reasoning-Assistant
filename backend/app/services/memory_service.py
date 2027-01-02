"""Service for extracting, persisting, retrieving, and managing personal memories."""

from dataclasses import dataclass
import re
import uuid

from fastapi import Depends
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.exceptions import BadRequestException, NotFoundException
from app.core.logging import get_logger
from app.database.base import utc_now
from app.database.models.user_memory import MemoryCategory, UserMemory
from app.database.session import get_db

logger = get_logger("nira.memory")

DEFAULT_LIST_MEMORIES_LIMIT = 100
DEFAULT_MAX_RELEVANT_MEMORIES = 10

_MAX_KEY_LENGTH = 100
_MAX_VALUE_LENGTH = 500
_KEY_PATTERN = re.compile(r"^[a-z][a-z0-9_]*$")

# Reject text containing credentials, financial numbers, or secret tokens.
_SENSITIVE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"\b(?:password|passcode|pin|otp|cvv|cvc|ssn|social security|"
        r"api[_\s-]?key|secret[_\s-]?key|access[_\s-]?token|refresh[_\s-]?token|"
        r"auth(?:entication)?[_\s-]?token|bearer|jwt|private[_\s-]?key|"
        r"credit[_\s-]?card|debit[_\s-]?card|bank[_\s-]?account|"
        r"routing[_\s-]?number|iban|swift)\b",
        re.IGNORECASE,
    ),
    re.compile(r"\bsk-[A-Za-z0-9]{16,}\b"),
    re.compile(r"\b(?:\d[ -]?){13,19}\b"),
)

# Skip hypothetical, quoted, or example clauses.
_HYPOTHETICAL_PATTERN = re.compile(
    r"\b(?:for example|e\.g\.|suppose|imagine|hypothetically|pretend|"
    r"if i say|if someone says|someone said|as an example|example:)\b",
    re.IGNORECASE,
)
_QUOTED_SEGMENT_PATTERN = re.compile(r"""(["'])(?:(?=(\\?))\2.)*?\1""")

_QUESTION_START_PATTERN = re.compile(
    r"^(?:what|who|where|when|why|how|which|is|are|do|does|did|can|could|would|should)\b",
    re.IGNORECASE,
)

# Human-readable labels for known memory keys when injecting into the system prompt.
_KEY_LABELS: dict[str, str] = {
    "name": "Name",
    "location": "Location",
    "occupation": "Occupation",
    "favorite_programming_language": "Preferred programming language",
    "answer_style": "Preferred answer style",
}

_KNOWN_PROGRAMMING_LANGUAGES = (
    "python|javascript|typescript|java|kotlin|swift|go|golang|rust|"
    "c\\+\\+|c#|csharp|ruby|php|dart|sql|scala|r|perl|elixir|haskell"
)

# Ordered deterministic extraction patterns: (memory_key, category, regex)
_EXTRACTION_RULES: tuple[tuple[str, MemoryCategory, re.Pattern[str]], ...] = (
    (
        "name",
        MemoryCategory.PERSONAL,
        re.compile(
            r"\b(?:my name is|change my name to|call me)\s+"
            r"([A-Za-z][A-Za-z' -]{0,48}?)"
            r"(?=\s+(?:now|please|instead|actually|and|but|because)\b|[.,!?;]|$)",
            re.IGNORECASE,
        ),
    ),
    (
        "location",
        MemoryCategory.LOCATION,
        re.compile(
            r"\b(?:i live in|i am based in|i'm based in|i am living in|i'm living in|my city is)\s+"
            r"([A-Za-z][A-Za-z .'-]{1,58}?)"
            r"(?=\s+(?:now|currently|and|but|because)\b|[.,!?;]|$)",
            re.IGNORECASE,
        ),
    ),
    (
        "occupation",
        MemoryCategory.WORK,
        re.compile(
            r"\b(?:i am (?:a|an)|i'm (?:a|an)|i work as (?:a|an)|my job is(?: being)?(?: a| an)?)\s+"
            r"([A-Za-z][A-Za-z0-9 /&+-]{1,58}?)"
            r"(?=\s+(?:now|currently|at|in|and|but|because)\b|[.,!?;]|$)",
            re.IGNORECASE,
        ),
    ),
    (
        "favorite_programming_language",
        MemoryCategory.PREFERENCE,
        re.compile(
            r"\b(?:my favou?rite (?:programming )?language is|i prefer programming in|"
            r"i prefer coding in|i prefer using|i prefer)\s+"
            rf"({_KNOWN_PROGRAMMING_LANGUAGES})\b",
            re.IGNORECASE,
        ),
    ),
    (
        "answer_style",
        MemoryCategory.PREFERENCE,
        re.compile(
            r"\b(?:i prefer|please give me|keep)\s+"
            r"(short|concise|brief|detailed|step-by-step|simple)\s+"
            r"(?:answers|responses|replies|explanations)\b",
            re.IGNORECASE,
        ),
    ),
)

_QUERY_KEY_HINTS: tuple[tuple[tuple[str, ...], str], ...] = (
    (("name", "who am i", "call me"), "name"),
    (("where", "live", "city", "location", "based", "from"), "location"),
    (("job", "work", "occupation", "profession", "role", "career", "developer", "engineer"), "occupation"),
    (("language", "programming", "code", "coding", "python", "javascript", "typescript", "prefer"), "favorite_programming_language"),
    (("short", "concise", "brief", "detailed", "style", "answer", "response"), "answer_style"),
)

_NON_NAME_WORDS = frozenset(
    {
        "a",
        "an",
        "the",
        "me",
        "my",
        "here",
        "there",
        "back",
        "ready",
        "fine",
        "good",
        "okay",
        "ok",
        "not",
        "sure",
        "busy",
        "sorry",
    }
)


@dataclass(frozen=True, slots=True)
class ExtractedFact:
    """Normalized fact deterministically extracted from user text."""

    memory_key: str
    memory_value: str
    category: MemoryCategory


def contains_sensitive_data(text: str) -> bool:
    """Return True if text appears to contain credentials or sensitive secrets."""
    return any(pattern.search(text) for pattern in _SENSITIVE_PATTERNS)


def _normalize_extracted_value(key: str, raw_value: str) -> str | None:
    """Clean and validate an extracted value before persistence."""
    cleaned = " ".join(raw_value.strip().split()).rstrip(".,!?;:")
    if not cleaned or len(cleaned) > _MAX_VALUE_LENGTH:
        return None
    if contains_sensitive_data(cleaned):
        return None

    if key == "name":
        lowered = cleaned.lower()
        if lowered in _NON_NAME_WORDS or len(cleaned) < 2:
            return None
        return " ".join(word.capitalize() for word in cleaned.split())

    if key == "location":
        if len(cleaned) < 2:
            return None
        return " ".join(word.capitalize() for word in cleaned.split())

    if key == "favorite_programming_language":
        canonical = {
            "python": "Python",
            "javascript": "JavaScript",
            "typescript": "TypeScript",
            "java": "Java",
            "kotlin": "Kotlin",
            "swift": "Swift",
            "go": "Go",
            "golang": "Go",
            "rust": "Rust",
            "c++": "C++",
            "c#": "C#",
            "csharp": "C#",
            "ruby": "Ruby",
            "php": "PHP",
            "dart": "Dart",
            "sql": "SQL",
            "scala": "Scala",
            "r": "R",
            "perl": "Perl",
            "elixir": "Elixir",
            "haskell": "Haskell",
        }
        return canonical.get(cleaned.lower(), cleaned)

    if key == "answer_style":
        return f"{cleaned.lower()} answers"

    return cleaned


def _split_candidate_clauses(text: str) -> list[str]:
    """Strip quoted spans and split text into declarative non-question clauses."""
    without_quotes = _QUOTED_SEGMENT_PATTERN.sub(" ", text)
    clauses: list[str] = []
    for part in re.split(r"[.!?\n]+", without_quotes):
        clause = part.strip()
        if not clause:
            continue
        if _HYPOTHETICAL_PATTERN.search(clause):
            continue
        if _QUESTION_START_PATTERN.match(clause):
            continue
        clauses.append(clause)
    return clauses


def extract_facts(text: str) -> list[ExtractedFact]:
    """Deterministically extract safe, high-confidence user facts from text."""
    stripped = text.strip()
    if not stripped or contains_sensitive_data(stripped):
        return []

    facts_by_key: dict[str, ExtractedFact] = {}
    for clause in _split_candidate_clauses(stripped):
        for memory_key, category, pattern in _EXTRACTION_RULES:
            match = pattern.search(clause)
            if match is None:
                continue
            normalized = _normalize_extracted_value(memory_key, match.group(1))
            if normalized is None:
                continue
            facts_by_key[memory_key] = ExtractedFact(
                memory_key=memory_key,
                memory_value=normalized,
                category=category,
            )

    return list(facts_by_key.values())


def _normalize_memory_key(raw_key: str) -> str:
    """Validate and normalize an explicit memory_key supplied via the API."""
    normalized = raw_key.strip().lower().replace(" ", "_").replace("-", "_")
    if not normalized or len(normalized) > _MAX_KEY_LENGTH or not _KEY_PATTERN.fullmatch(normalized):
        raise BadRequestException(
            "memory_key must start with a letter and contain only lowercase letters, numbers, or underscores.",
            error_code="INVALID_MEMORY_KEY",
        )
    return normalized


def _format_key_label(memory_key: str) -> str:
    """Return a friendly label for a stored memory key."""
    return _KEY_LABELS.get(memory_key, memory_key.replace("_", " ").capitalize())


def format_memory_context(memories: list[UserMemory]) -> str:
    """Format user memories into a concise system-prompt context block."""
    if not memories:
        return ""
    lines = ["Relevant information about the current user:"]
    for memory in memories:
        label = _format_key_label(memory.memory_key)
        lines.append(f"- {label}: {memory.memory_value}")
    lines.append("Use this information when relevant. Do not invent additional personal facts.")
    return "\n".join(lines)


class MemoryService:
    """Manages user-scoped long-term memories in SQLAlchemy."""

    def __init__(self, db: Session) -> None:
        self._db = db

    def upsert_memory(
        self,
        user_id: str,
        memory_key: str,
        memory_value: str,
        *,
        category: MemoryCategory | str = MemoryCategory.OTHER,
        source_session_id: uuid.UUID | None = None,
    ) -> UserMemory:
        """Create a new memory or update the existing record for (user_id, memory_key)."""
        normalized_key = _normalize_memory_key(memory_key)
        cleaned_value = " ".join(memory_value.strip().split())
        if not cleaned_value:
            raise BadRequestException(
                "memory_value cannot be empty.",
                error_code="EMPTY_MEMORY_VALUE",
            )
        if len(cleaned_value) > _MAX_VALUE_LENGTH:
            raise BadRequestException(
                f"memory_value cannot exceed {_MAX_VALUE_LENGTH} characters.",
                error_code="INVALID_MEMORY_VALUE",
            )
        if contains_sensitive_data(cleaned_value) or contains_sensitive_data(normalized_key):
            raise BadRequestException(
                "Sensitive credentials or secrets cannot be stored in personal memory.",
                error_code="SENSITIVE_MEMORY_REJECTED",
            )

        resolved_category = (
            category.value if isinstance(category, MemoryCategory) else str(category).strip().lower()
        )
        stmt = select(UserMemory).where(
            UserMemory.user_id == user_id,
            UserMemory.memory_key == normalized_key,
        )
        existing = self._db.execute(stmt).scalar_one_or_none()
        now = utc_now()

        try:
            if existing is not None:
                existing.memory_value = cleaned_value
                existing.category = resolved_category
                if source_session_id is not None:
                    existing.source_session_id = source_session_id
                existing.updated_at = now
                self._db.commit()
                self._db.refresh(existing)
                logger.info(
                    "Updated user memory (user_id=%s, key=%s, category=%s)",
                    user_id,
                    normalized_key,
                    resolved_category,
                )
                return existing

            memory = UserMemory(
                user_id=user_id,
                memory_key=normalized_key,
                memory_value=cleaned_value,
                category=resolved_category,
                source_session_id=source_session_id,
                created_at=now,
                updated_at=now,
            )
            self._db.add(memory)
            self._db.commit()
            self._db.refresh(memory)
            logger.info(
                "Created user memory (user_id=%s, key=%s, category=%s)",
                user_id,
                normalized_key,
                resolved_category,
            )
            return memory
        except Exception:
            self._db.rollback()
            raise

    def list_memories(
        self,
        user_id: str,
        *,
        category: MemoryCategory | str | None = None,
        limit: int = DEFAULT_LIST_MEMORIES_LIMIT,
    ) -> list[UserMemory]:
        """List memories belonging strictly to `user_id`, newest updated first."""
        if limit < 1:
            raise BadRequestException(
                "limit must be at least 1.",
                error_code="INVALID_PAGINATION",
            )
        stmt = select(UserMemory).where(UserMemory.user_id == user_id)
        if category is not None:
            resolved_category = (
                category.value if isinstance(category, MemoryCategory) else str(category).strip().lower()
            )
            stmt = stmt.where(UserMemory.category == resolved_category)
        stmt = stmt.order_by(desc(UserMemory.updated_at), desc(UserMemory.created_at)).limit(limit)
        return list(self._db.execute(stmt).scalars().all())

    def get_memory(self, user_id: str, memory_id: uuid.UUID) -> UserMemory:
        """Retrieve a specific memory owned by `user_id` or raise NotFoundException."""
        stmt = select(UserMemory).where(
            UserMemory.id == memory_id,
            UserMemory.user_id == user_id,
        )
        memory = self._db.execute(stmt).scalar_one_or_none()
        if memory is None:
            raise NotFoundException(
                "Memory was not found.",
                error_code="MEMORY_NOT_FOUND",
            )
        return memory

    def delete_memory(self, user_id: str, memory_id: uuid.UUID) -> None:
        """Delete a memory owned by `user_id` or raise NotFoundException."""
        memory = self.get_memory(user_id, memory_id)
        try:
            self._db.delete(memory)
            self._db.commit()
        except Exception:
            self._db.rollback()
            raise
        logger.info("Deleted user memory (user_id=%s, memory_id=%s)", user_id, memory_id)

    def get_relevant_memories(
        self,
        user_id: str,
        query: str,
        *,
        max_memories: int = DEFAULT_MAX_RELEVANT_MEMORIES,
    ) -> list[UserMemory]:
        """Fetch up to `max_memories` for `user_id` in one query, prioritizing query matches."""
        if max_memories < 1:
            return []

        all_memories = self.list_memories(user_id, limit=DEFAULT_LIST_MEMORIES_LIMIT)
        if not all_memories:
            return []

        lowered_query = query.lower()
        query_words = set(re.findall(r"[a-z0-9]+", lowered_query))
        hinted_keys: set[str] = set()
        for phrases, target_key in _QUERY_KEY_HINTS:
            if any(phrase in lowered_query for phrase in phrases):
                hinted_keys.add(target_key)

        def _score(memory: UserMemory) -> int:
            score = 0
            if memory.memory_key in hinted_keys:
                score += 10
            key_words = set(memory.memory_key.split("_"))
            if key_words & query_words:
                score += 5
            if memory.category == MemoryCategory.PERSONAL.value:
                score += 2
            elif memory.category == MemoryCategory.PREFERENCE.value:
                score += 1
            return score

        ranked = sorted(all_memories, key=_score, reverse=True)
        return ranked[:max_memories]

    def extract_and_save_from_message(
        self,
        user_id: str,
        content: str,
        *,
        source_session_id: uuid.UUID | None = None,
    ) -> list[UserMemory]:
        """Extract deterministic facts from a user message and persist them."""
        facts = extract_facts(content)
        if not facts:
            return []

        saved: list[UserMemory] = []
        for fact in facts:
            saved.append(
                self.upsert_memory(
                    user_id=user_id,
                    memory_key=fact.memory_key,
                    memory_value=fact.memory_value,
                    category=fact.category,
                    source_session_id=source_session_id,
                )
            )
        return saved


def get_memory_service(db: Session = Depends(get_db)) -> MemoryService:
    """FastAPI dependency returning a MemoryService bound to the request DB session."""
    return MemoryService(db=db)
