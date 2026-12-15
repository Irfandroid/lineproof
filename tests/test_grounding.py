import json

import pytest

from lineproof.grounding import (
    build_facts,
    compose_template,
    generate_preview,
    retrieve,
    verify_preview,
)


def sample_match():
    return {
        "match_id": "f1-2022-23-20220813-paris-sg-montpellier",
        "league": "F1", "league_name": "Ligue 1", "season": "2022-23", "date": "2022-08-13",
        "home_team": "Paris SG", "away_team": "Montpellier", "home_goals": 5, "away_goals": 2, "result": "H",
        "probs": {"home": 0.62, "draw": 0.21, "away": 0.17, "over25": 0.58, "under25": 0.42},
        "fair_odds": {"home": 1.613, "draw": 4.762, "away": 5.882, "over25": 1.724, "under25": 2.381},
        "market": {
            "close_1x2": [1.45, 4.9, 6.5], "close_1x2_probs": [0.655, 0.194, 0.151],
            "open_1x2": [1.5, 4.8, 6.2], "close_ou25": [1.8, 2.0], "close_ou25_probs": [0.526, 0.474],
            "open_ou25": [1.8, 2.0], "source_1x2": "pinnacle_close", "source_ou25": "pinnacle_close",
            "source_ah": "pinnacle_close",
        },
        "ah": {
            "open_line": -1.5, "close_line": -1.75, "model_line": -1.75,
            "model_home_prob": 0.55, "model_away_prob": 0.45,
            "market_home_prob": 0.52, "market_away_prob": 0.48,
        },
        "ratings": {
            "elo_home": 1780.5, "elo_away": 1602.3, "glicko_home": 1755.2, "glicko_away": 1610.4,
            "form5_points_home": 2.4, "form5_points_away": 1.8,
            "form5_gf_home": 2.6, "form5_ga_home": 1.0, "form5_gf_away": 1.4, "form5_ga_away": 1.6,
            "rest_days_home": 7, "rest_days_away": 6,
        },
        "model": {"lambda_home": 2.25, "lambda_away": 0.67, "rho": -0.02},
        "scorelines": [[0.1] * 6 for _ in range(6)],
    }


def test_build_facts_has_stable_ids_and_display_values():
    facts = build_facts(sample_match())
    assert facts["model.1x2.home"]["display"] == "62.0%"
    assert facts["model.fair_odds.home"]["value"] == pytest.approx(1.613)
    assert "market.close.1x2.home" in facts
    assert facts["market.close.1x2.home"]["display"] == "65.5%"
    assert "edge.1x2.home" in facts
    assert facts["rating.elo.diff"]["value"] == pytest.approx(178.2)
    assert "model.ah.home" in facts and "rest.days.home" in facts


def test_retrieve_ranks_asian_handicap_doc_first():
    docs = retrieve("asian handicap quarter line push settlement", k=3)
    assert docs[0]["id"] == "ah_settlement"
    docs2 = retrieve("closing line value beat closing price", k=3)
    assert docs2[0]["id"] in ("closing_line_value", "margin_removal")


def test_template_preview_is_grounded_and_verified():
    facts = build_facts(sample_match())
    docs = retrieve("model probabilities market margin calibration asian handicap", k=6)
    preview = compose_template(sample_match(), facts, docs)
    report = verify_preview(preview, facts)
    assert report["valid"] is True, report["errors"]
    assert report["checked_numbers"] >= 5
    assert preview["generator"] == "template"
    text = " ".join(p["text"] for p in preview["paragraphs"])
    assert "62.0%" in text
    assert "Asian Handicap" in text


def test_verifier_rejects_hallucinated_number_fake_citation_and_banned_claim():
    facts = build_facts(sample_match())
    docs = retrieve("model market", k=6)
    preview = compose_template(sample_match(), facts, docs)

    bad = json.loads(json.dumps(preview))
    bad["paragraphs"][0]["text"] = bad["paragraphs"][0]["text"].replace("62.0%", "77.7%")
    report = verify_preview(bad, facts)
    assert report["valid"] is False
    assert any("numeric" in e.lower() or "number" in e.lower() for e in report["errors"])

    fake_cite = json.loads(json.dumps(preview))
    fake_cite["paragraphs"][0]["fact_ids"].append("model.secret.edge")
    assert verify_preview(fake_cite, facts)["valid"] is False

    fake_doc = json.loads(json.dumps(preview))
    fake_doc["paragraphs"][0]["doc_ids"].append("doc_does_not_exist")
    assert verify_preview(fake_doc, facts)["valid"] is False

    banned = json.loads(json.dumps(preview))
    banned["paragraphs"][0]["text"] += " This is a guaranteed win."
    report = verify_preview(banned, facts)
    assert report["valid"] is False
    assert any("claim" in e.lower() or "banned" in e.lower() for e in report["errors"])

    empty = {"headline": "x", "paragraphs": []}
    assert verify_preview(empty, facts)["valid"] is False

    bad_headline = json.loads(json.dumps(preview))
    bad_headline["headline"] = "Home win probability 99%"
    report = verify_preview(bad_headline, facts)
    assert report["valid"] is False
    assert any("headline" in e.lower() and "numeric" in e.lower() for e in report["errors"])


class FakeProvider:
    def __init__(self, payload=None, exc=None):
        self.payload = payload
        self.exc = exc
        self.called = False

    def complete(self, messages, **kwargs):
        self.called = True
        if self.exc:
            raise self.exc
        return self.payload if isinstance(self.payload, str) else json.dumps(self.payload)


def test_generate_preview_using_provider_and_fallback_on_hallucination():
    facts = build_facts(sample_match())
    # Build a valid LLM payload using facts and docs so every number is grounded.
    p0 = facts["model.1x2.home"]["display"]
    f0 = facts["model.fair_odds.home"]["display"]
    llm_payload = {
        "headline": "Model sees a home edge",
        "paragraphs": [{
            "text": f"The model gives the home side {p0} (fair odds {f0}) in this historical fixture.",
            "fact_ids": ["model.1x2.home", "model.fair_odds.home"],
            "doc_ids": ["how_probabilities"],
        }],
    }
    provider = FakeProvider(payload=llm_payload)
    result = generate_preview(sample_match(), provider=provider)
    assert provider.called
    assert result["generator"] == "llm"
    assert result["verification"]["valid"] is True
    assert result["paragraphs"][0]["text"].startswith("The model gives")

    hallucinated = {
        "headline": "x",
        "paragraphs": [{
            "text": "The model gives the home side 88.8% (fair odds 1.13).",
            "fact_ids": ["model.1x2.home", "model.fair_odds.home"], "doc_ids": ["how_probabilities"],
        }],
    }
    fallback = generate_preview(sample_match(), provider=FakeProvider(payload=hallucinated))
    assert fallback["generator"] == "template_fallback"
    assert fallback["verification"]["valid"] is True
    assert fallback["fallback_reason"]

    timeout = generate_preview(sample_match(), provider=FakeProvider(exc=TimeoutError("provider timeout")))
    assert timeout["generator"] == "template_fallback"
    assert "timeout" in timeout["fallback_reason"].lower()

    not_json = generate_preview(sample_match(), provider=FakeProvider(payload="not json at all"))
    assert not_json["generator"] == "template_fallback"


def test_verifier_handles_malformed_citation_types_without_crashing():
    facts = build_facts(sample_match())
    p0 = facts["model.1x2.home"]["display"]
    malformed = {
        "headline": "Model view",
        "paragraphs": [{
            "text": f"The model gives the home side {p0}.",
            "fact_ids": [{"bad": "fact"}], "doc_ids": [["bad", "doc"]],
        }],
    }
    report = verify_preview(malformed, facts)
    assert report["valid"] is False
    assert any("citation" in e for e in report["errors"])

    fallback = generate_preview(sample_match(), provider=FakeProvider(payload=malformed))
    assert fallback["generator"] == "template_fallback"
    assert fallback["verification"]["valid"] is True
    assert "fallback_reason" in fallback

    headline_number = {
        "headline": "Home win 99%",
        "paragraphs": [{
            "text": f"The model gives the home side {p0}.",
            "fact_ids": ["model.1x2.home"], "doc_ids": ["how_probabilities"],
        }],
    }
    fallback2 = generate_preview(sample_match(), provider=FakeProvider(payload=headline_number))
    assert fallback2["generator"] == "template_fallback"
    assert "headline" in fallback2["fallback_reason"].lower()
