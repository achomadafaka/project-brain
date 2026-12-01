"""Living research dossiers built on the Brain's existing graph.

This is deliberately a thin domain layer: entities are identities, facts are
auditable claims/revisions, and links are relationships.  It never copies
ledger, lesson-book, or thesis-journal records; callers store their stable
record reference in ``authority_ref`` instead.
"""
from __future__ import annotations

import json
from dataclasses import dataclass

from brain import RELS
from brain import api
from brain.store import BrainRefused

DOSSIER_TYPES = {
    "trader", "wallet", "holder", "project", "token", "team", "developer",
    "technology", "narrative",
}
CLAIM_KINDS = {"observation", "finding", "measurement", "decision", "settled"}
CLAIM_STATES = {"observation", "verified", "inference", "hypothesis", "speculation", "uncertain", "lesson", "correction"}


@dataclass(frozen=True)
class Dossier:
    entity: dict
    facts: list[dict]


def _check_type(kind: str) -> None:
    if kind not in DOSSIER_TYPES:
        raise BrainRefused("dossier type must be one of " + ", ".join(sorted(DOSSIER_TYPES)))


def _detail(*, state: str, field: str, value, matters: str | None,
            authority_ref: str | None, observed_at: str | None, question: str | None) -> str:
    if state not in CLAIM_STATES:
        raise BrainRefused("claim state must be one of " + ", ".join(sorted(CLAIM_STATES)))
    if not field.strip():
        raise BrainRefused("dossier field is required")
    body = {"dossier_field": field.strip(), "claim_state": state, "value": value}
    if matters is not None:
        body["why_it_matters"] = matters
    if authority_ref is not None:
        body["authority_ref"] = authority_ref
    if observed_at is not None:
        body["observed_at"] = observed_at
    if question is not None:
        body["outstanding_question"] = question
    return json.dumps(body, sort_keys=True, ensure_ascii=False)


def ensure(store, *, kind: str, name: str, role: str, section: str,
           aliases=(), summary: str | None = None) -> dict:
    """Return the stable entity, creating it only when absent.

    Identity is exact (case-insensitive name or exact alias); no identity
    inference is performed for wallets, people, or affiliations.
    """
    _check_type(kind)
    existing = store.find_entity(kind, name)
    if existing:
        return existing
    sections = store.sections([section])
    if not sections:
        raise BrainRefused(f"no section {section!r}")
    return store.insert("brain_entities", {
        "type": kind, "name": name.strip(), "aliases": list(aliases),
        "summary": summary, "section_id": sections[0]["id"],
    })


def claim(store, *, kind: str, name: str, role: str, field: str, value,
          evidence: list[dict], state: str = "uncertain", matters: str | None = None,
          authority_ref: str | None = None, observed_at: str | None = None,
          question: str | None = None, section: str = "general", valid_from: str | None = None,
          episode_ids=(), repo=None) -> dict:
    """Append one dossier claim through the normal Brain write/evidence gate."""
    statement = f"{kind} {name.strip()} has dossier field {field.strip()}"
    draft = {
        "kind": "observation" if state == "uncertain" and not evidence else "finding",
        "statement": statement, "detail": _detail(state=state, field=field, value=value,
            matters=matters, authority_ref=authority_ref, observed_at=observed_at,
            question=question), "author": role,
        "entities": [{"type": kind, "name": name}], "section": section,
        "evidence": evidence, "episode_ids": list(episode_ids),
    }
    if valid_from:
        draft["valid_from"] = valid_from
    result = api.write_fact(store, draft, repo=repo or store.config.root, interactive=False,
                            fetched=True)
    if result.get("status") not in ("written", "noop"):
        raise BrainRefused(str(result.get("errors") or result))
    return result


def relate(store, *, from_kind: str, from_name: str, to_kind: str, to_name: str,
           rel: str, role: str, section: str = "general") -> dict:
    """Add an explicit relationship; uncertainty belongs in a separate claim."""
    _check_type(from_kind); _check_type(to_kind)
    if rel not in RELS:
        raise BrainRefused("invalid dossier relationship")
    left = ensure(store, kind=from_kind, name=from_name, role=role, section=section)
    right = ensure(store, kind=to_kind, name=to_name, role=role, section=section)
    return store.insert("brain_links", {"from_id": left["id"], "from_kind": "entity",
        "to_id": right["id"], "to_kind": "entity", "rel": rel, "author": role})


def read(store, *, kind: str, name: str) -> Dossier:
    _check_type(kind)
    entity = store.find_entity(kind, name)
    if not entity:
        raise BrainRefused(f"no dossier {kind}:{name}")
    return Dossier(entity=entity, facts=list(reversed(store.find_facts([entity["id"]], live_only=False))))


def search(store, question: str, *, limit: int = 15) -> list[dict]:
    """Relevance search using the Brain's existing lexical/vector retrieval."""
    from brain.search import ask
    return ask(store, question, limit=limit)
