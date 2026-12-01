import json
from pathlib import Path

from brain import dossiers
from fake_store import FakeStore
from conftest import make_config


REPO = Path(__file__).resolve().parents[1]
EVIDENCE = [{"type": "path", "ref": "pyproject.toml"}]


def store():
    cfg = make_config()
    cfg.roles["researcher"] = "Researches."
    cfg.entity_types = tuple(dict.fromkeys((*cfg.entity_types, *dossiers.DOSSIER_TYPES)))
    s = FakeStore(cfg)
    s.ensure_sections(["general"])
    return s


def test_dossier_acceptance_identity_history_links_and_retrieval():
    s = store()
    trader = dossiers.claim(s, kind="trader", name="earlybird", role="researcher",
                            field="research_specialization", value="protocol infrastructure",
                            state="inference", evidence=EVIDENCE, matters="early technical discovery",
                            repo=REPO)
    wallet = dossiers.claim(s, kind="wallet", name="solana:ABC", role="researcher",
                            field="chain_and_address", value={"chain": "solana", "address": "ABC"},
                            state="verified", evidence=EVIDENCE, repo=REPO)
    project = dossiers.claim(s, kind="project", name="Project X", role="researcher",
                             field="historical_position", value="observed before appreciation",
                             state="observation", evidence=EVIDENCE, repo=REPO)
    assert trader["fact"]["status"] == "unverified"
    assert wallet["fact"]["entity_ids"]
    dossiers.relate(s, from_kind="trader", from_name="earlybird", to_kind="wallet",
                    to_name="solana:ABC", rel="candidate", role="researcher")
    dossiers.relate(s, from_kind="wallet", from_name="solana:ABC", to_kind="project",
                    to_name="Project X", rel="derived_from", role="researcher")
    d = dossiers.read(s, kind="trader", name="earlybird")
    assert len(d.facts) == 1
    assert json.loads(d.facts[0]["detail"])["claim_state"] == "inference"
    assert len(s.rows["brain_links"]) == 2


def test_dossier_correction_keeps_previous_revision_and_uncertain_identity():
    s = store()
    first = dossiers.claim(s, kind="trader", name="earlybird", role="researcher",
                           field="promotional_incentive", value="unknown", state="uncertain",
                           evidence=EVIDENCE, repo=REPO)
    second = dossiers.claim(s, kind="trader", name="earlybird", role="reviewer",
                            field="promotional_incentive", value="possible paid promotion",
                            state="correction", evidence=EVIDENCE, repo=REPO)
    assert first["fact"]["id"] != second["fact"]["id"]
    d = dossiers.read(s, kind="trader", name="earlybird")
    assert len(d.facts) == 2
    assert {json.loads(f["detail"])["claim_state"] for f in d.facts} == {"uncertain", "correction"}
    # No person-level identity inference: a wallet relationship is explicit and separately typed.
    dossiers.ensure(s, kind="wallet", name="solana:ABC", role="researcher", section="general")
    assert s.find_entity("trader", "solana:ABC") is None
