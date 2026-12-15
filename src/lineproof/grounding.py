"""Grounded match previews: structured facts, BM25 retrieval, verifier, LLM adapter."""

from __future__ import annotations

import json
import math
import os
import re
import urllib.request
from collections import Counter
from copy import deepcopy
from typing import Any

CORPUS: list[dict[str, str]] = [
    {
        "id": "how_probabilities",
        "title": "How model probabilities are produced",
        "text": "Pre-match probabilities blend a time-decayed Dixon-Coles Poisson goal model, a multinomial logistic rating model and LightGBM. Pool weights and temperature scaling are chosen on the immediately preceding validation season. Probabilities are research outputs, not betting advice.",
    },
    {
        "id": "ah_settlement",
        "title": "Asian Handicap settlement",
        "text": "An Asian Handicap line is applied to the home team. Quarter lines split the stake across adjacent half and whole lines: a quarter line can produce half win, push or half loss. Effective cover probability excludes the push mass and divides home active win mass by total active home and away mass, matching no-vig two-way pricing.",
    },
    {
        "id": "margin_removal",
        "title": "Margin removal and no-vig fair odds",
        "text": "Bookmaker odds contain an overround. Multiplicative margin removal normalises implied probabilities. Power removes margin with an exponent; Shin adjusts for favourite-longshot bias. No-vig closing odds are the market benchmark.",
    },
    {
        "id": "closing_line_value",
        "title": "Closing line value and paper strategy",
        "text": "Closing line value compares a taken opening price with the closing price. Beating the closing line is not the same as profitable betting: paper strategy ROI, hit rate and drawdown must be reported honestly against a sharp closing market.",
    },
    {
        "id": "calibration",
        "title": "Calibration and scoring rules",
        "text": "Calibration measures whether predicted probabilities match observed frequencies. Log loss, Brier score, ranked probability score and expected calibration error are reported with reliability curves against the closing market benchmark.",
    },
    {
        "id": "ratings",
        "title": "Elo, Glicko and form features",
        "text": "Dynamic Elo with home advantage and goal-difference weighting, Glicko rating and deviation, rolling form, rest days and fixture congestion are computed strictly before kickoff. Future matches never enter pre-match features.",
    },
    {
        "id": "inplay_replay",
        "title": "In-play replay engine",
        "text": "The in-play engine reprices remaining goals with a Poisson model, empirically estimated score-state multipliers and red-card adjustments. Events come from historical StatsBomb replay timelines, not a live feed. Critical events suspend the market before reopening.",
    },
    {
        "id": "xg_model",
        "title": "Shot expected goals model",
        "text": "A logistic xG model uses shot distance, angle, body part, set piece and first-time flags from StatsBomb open data. It is evaluated on a match-grouped holdout against StatsBomb xG and is shown as replay context.",
    },
    {
        "id": "data_provenance",
        "title": "Data provenance and scope",
        "text": "European league results and odds come from football-data.co.uk via a GitHub mirror; event replays come from StatsBomb open data. The project is research only, covers five European leagues and J1 external validation, and does not accept wagers.",
    },
]
DOC_INDEX = {doc["id"]: doc for doc in CORPUS}

NUMBER_RE = re.compile(r"(?<![A-Za-z0-9])(-?\d+(?:\.\d+)?)(%?)(?![A-Za-z0-9])")
BANNED_RE = re.compile(
    r"\b(guaranteed?|risk[- ]free|sure (?:win|bet|thing)|can'?t lose|cannot lose|lock|free money|"
    r"bet now|place (?:a|your) bet|sure thing|no[- ]risk)\b",
    re.IGNORECASE,
)

LLM_SYSTEM_PROMPT = """You write a short, strictly grounded football match preview from supplied facts.
Return ONLY a JSON object: {"headline": "...", "paragraphs": [{"text": "...", "fact_ids": ["..."], "doc_ids": ["..."]}]}.
Rules:
- Use only facts in the FACTS map. Every number in text must be copied exactly from a display value of a fact cited in that paragraph, and the fact id must be listed in fact_ids.
- Cite at least one fact and at least one doc per paragraph. doc_ids must come from DOCS.
- 2 to 4 paragraphs, maximum 120 words total.
- The headline must contain no numbers at all.
- Research framing only. Never give betting advice and never use words such as guaranteed, risk-free, sure win, lock, free money, bet now, or place a bet.
- Do not mention dates, seasons, scores or any number that is not in cited facts."""


def _pct(x: float) -> str:
    return f"{x * 100:.1f}%"


def _odds(x: float) -> str:
    return f"{x:.2f}"


def _line(x: float) -> str:
    return f"{x:+g}"


def _fact(value: float, display: str) -> dict[str, Any]:
    return {"value": float(value), "display": display}


def build_facts(match: dict) -> dict[str, dict[str, Any]]:
    """Structured fact map with stable IDs, numeric values and exact display strings."""
    p = match["probs"]
    fo = match["fair_odds"]
    ratings = match.get("ratings") or {}
    market = match.get("market") or {}
    ah = match.get("ah") or {}
    facts: dict[str, dict[str, Any]] = {
        "context.home_team": {"value": str(match["home_team"]), "display": str(match["home_team"])},
        "context.away_team": {"value": str(match["away_team"]), "display": str(match["away_team"])},
        "context.league": {"value": str(match.get("league_name", match.get("league", ""))), "display": str(match.get("league_name", match.get("league", "")))},
        "model.1x2.home": _fact(p["home"], _pct(p["home"])),
        "model.1x2.draw": _fact(p["draw"], _pct(p["draw"])),
        "model.1x2.away": _fact(p["away"], _pct(p["away"])),
        "model.fair_odds.home": _fact(fo["home"], _odds(fo["home"])),
        "model.fair_odds.draw": _fact(fo["draw"], _odds(fo["draw"])),
        "model.fair_odds.away": _fact(fo["away"], _odds(fo["away"])),
        "model.ou25.line": _fact(2.5, "2.5"),
        "model.ou25.over": _fact(p["over25"], _pct(p["over25"])),
        "model.ou25.under": _fact(p["under25"], _pct(p["under25"])),
        "model.fair_odds.over25": _fact(fo["over25"], _odds(fo["over25"])),
    }
    market_probs = market.get("close_1x2_probs")
    if market_probs and len(market_probs) == 3 and all(v is not None for v in market_probs):
        for key, val in zip(("home", "draw", "away"), market_probs):
            facts[f"market.close.1x2.{key}"] = _fact(val, _pct(val))
            facts[f"edge.1x2.{key}"] = _fact(p[key] - val, f"{(p[key] - val) * 100:+.1f}%")
    market_ou = market.get("close_ou25_probs")
    if market_ou and len(market_ou) == 2 and all(v is not None for v in market_ou):
        facts["market.close.ou25.over"] = _fact(market_ou[0], _pct(market_ou[0]))
        facts["edge.ou25.over"] = _fact(p["over25"] - market_ou[0], f"{(p['over25'] - market_ou[0]) * 100:+.1f}%")
    if ah.get("model_line") is not None and ah.get("model_home_prob") is not None:
        line = float(ah["model_line"])
        ah_home = float(ah["model_home_prob"])
        facts["model.ah.line"] = {"value": line, "display": _line(line)}
        facts["model.ah.home"] = _fact(ah_home, _pct(ah_home))
        facts["model.fair_odds.ah_home"] = _fact(1.0 / max(ah_home, 1e-6), _odds(1.0 / max(ah_home, 1e-6)))
        if ah.get("market_home_prob") is not None:
            mkt_ah = float(ah["market_home_prob"])
            facts["market.close.ah.home"] = _fact(mkt_ah, _pct(mkt_ah))
            facts["edge.ah.home"] = _fact(ah_home - mkt_ah, f"{(ah_home - mkt_ah) * 100:+.1f}%")
    if ratings:
        elo_h = float(ratings.get("elo_home", 0.0))
        elo_a = float(ratings.get("elo_away", 0.0))
        diff = elo_h - elo_a
        facts["rating.elo.home"] = _fact(elo_h, f"{elo_h:.1f}")
        facts["rating.elo.away"] = _fact(elo_a, f"{elo_a:.1f}")
        facts["rating.elo.diff"] = _fact(diff, f"{diff:+.1f}")
        facts["form.points.home"] = _fact(float(ratings.get("form5_points_home", 0.0)), f"{float(ratings.get('form5_points_home', 0.0)):.2f}")
        facts["form.points.away"] = _fact(float(ratings.get("form5_points_away", 0.0)), f"{float(ratings.get('form5_points_away', 0.0)):.2f}")
        facts["rest.days.home"] = _fact(float(ratings.get("rest_days_home", 0.0)), f"{float(ratings.get('rest_days_home', 0.0)):.0f}")
        facts["rest.days.away"] = _fact(float(ratings.get("rest_days_away", 0.0)), f"{float(ratings.get('rest_days_away', 0.0)):.0f}")
    return facts


# ---------------------------------------------------------------------------
# BM25 retrieval
# ---------------------------------------------------------------------------
def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def retrieve(query: str, corpus: list[dict[str, str]] | None = None, k: int = 3) -> list[dict[str, Any]]:
    docs = corpus or CORPUS
    q_terms = _tokenize(query)
    tokenized = [_tokenize(d["title"] + " " + d["text"]) for d in docs]
    n = len(docs)
    avg_len = sum(len(t) for t in tokenized) / max(n, 1)
    df = Counter()
    for toks in tokenized:
        for term in set(toks):
            df[term] += 1
    results = []
    k1, b = 1.5, 0.75
    for doc, toks in zip(docs, tokenized):
        tf = Counter(toks)
        score = 0.0
        for term in q_terms:
            if term not in tf:
                continue
            idf = math.log(1.0 + (n - df[term] + 0.5) / (df[term] + 0.5))
            denom = tf[term] + k1 * (1.0 - b + b * len(toks) / avg_len)
            score += idf * tf[term] * (k1 + 1.0) / denom
        if score > 0:
            results.append({"id": doc["id"], "title": doc["title"], "text": doc["text"], "score": round(score, 4)})
    results.sort(key=lambda item: item["score"], reverse=True)
    return results[:k]


def _citations(doc_ids: list[str]) -> list[dict[str, str]]:
    seen = []
    for doc_id in doc_ids:
        if doc_id in DOC_INDEX and doc_id not in seen:
            seen.append(doc_id)
    return [{"id": doc_id, "title": DOC_INDEX[doc_id]["title"], "text": DOC_INDEX[doc_id]["text"]} for doc_id in seen]


# ---------------------------------------------------------------------------
# Template composer
# ---------------------------------------------------------------------------
def compose_template(match: dict, facts: dict[str, dict], docs: list[dict] | None = None) -> dict:
    """Deterministic preview written only from facts and curated corpus docs."""
    home, away = facts["context.home_team"]["display"], facts["context.away_team"]["display"]
    paragraphs: list[dict] = []
    paragraphs.append({
        "text": (
            f"{home} vs {away}. The pre-match model gives the home side {facts['model.1x2.home']['display']}, "
            f"the draw {facts['model.1x2.draw']['display']} and the away side {facts['model.1x2.away']['display']}. "
            f"Fair odds are {facts['model.fair_odds.home']['display']}, {facts['model.fair_odds.draw']['display']} "
            f"and {facts['model.fair_odds.away']['display']}."
        ),
        "fact_ids": [
            "context.home_team", "context.away_team", "model.1x2.home", "model.1x2.draw", "model.1x2.away",
            "model.fair_odds.home", "model.fair_odds.draw", "model.fair_odds.away",
        ],
        "doc_ids": ["how_probabilities"],
    })
    if all(k in facts for k in ("market.close.1x2.home", "market.close.1x2.draw", "market.close.1x2.away")):
        paragraphs.append({
            "text": (
                f"The margin-free closing market implies {facts['market.close.1x2.home']['display']} for {home}, "
                f"{facts['market.close.1x2.draw']['display']} for the draw and {facts['market.close.1x2.away']['display']} for {away}. "
                f"Model minus market is {facts['edge.1x2.home']['display']} on the home side, "
                f"{facts['edge.1x2.draw']['display']} on the draw and {facts['edge.1x2.away']['display']} on the away side."
            ),
            "fact_ids": [
                "context.home_team", "context.away_team", "market.close.1x2.home", "market.close.1x2.draw",
                "market.close.1x2.away", "edge.1x2.home", "edge.1x2.draw", "edge.1x2.away",
            ],
            "doc_ids": ["margin_removal", "closing_line_value"],
        })
    ou_text = (
        f"Over {facts['model.ou25.line']['display']} goals is rated {facts['model.ou25.over']['display']} "
        f"(fair odds {facts['model.fair_odds.over25']['display']}); under {facts['model.ou25.line']['display']} is "
        f"{facts['model.ou25.under']['display']}."
    )
    ou_facts = ["model.ou25.line", "model.ou25.over", "model.ou25.under", "model.fair_odds.over25"]
    if all(k in facts for k in ("model.ah.line", "model.ah.home", "model.fair_odds.ah_home")):
        ou_text += (
            f" On the {facts['model.ah.line']['display']} Asian Handicap line the model's effective home-cover "
            f"probability is {facts['model.ah.home']['display']} (fair odds {facts['model.fair_odds.ah_home']['display']})"
        )
        ou_facts += ["model.ah.line", "model.ah.home", "model.fair_odds.ah_home"]
        if "market.close.ah.home" in facts:
            ou_text += f", versus {facts['market.close.ah.home']['display']} from the closing market."
            ou_facts.append("market.close.ah.home")
        else:
            ou_text += "."
    paragraphs.append({"text": ou_text, "fact_ids": ou_facts, "doc_ids": ["ah_settlement", "margin_removal"]})

    if all(k in facts for k in ("rating.elo.home", "rating.elo.away", "rating.elo.diff")):
        fav = home if facts["rating.elo.diff"]["value"] >= 0 else away
        paragraphs.append({
            "text": (
                f"Ratings and schedule: Elo is {facts['rating.elo.home']['display']} for {home} and "
                f"{facts['rating.elo.away']['display']} for {away}, a gap of {facts['rating.elo.diff']['display']} "
                f"in favour of {fav}. Last-five points per game are {facts['form.points.home']['display']} versus "
                f"{facts['form.points.away']['display']}, with rest days {facts['rest.days.home']['display']} versus "
                f"{facts['rest.days.away']['display']}."
            ),
            "fact_ids": [
                "context.home_team", "context.away_team", "rating.elo.home", "rating.elo.away", "rating.elo.diff",
                "form.points.home", "form.points.away", "rest.days.home", "rest.days.away",
            ],
            "doc_ids": ["ratings"],
        })
    paragraphs.append({
        "text": (
            "This is an out-of-sample historical fixture from the walk-forward test. Calibration and closing-line "
            "checks are reported in the backtest. Research only; not betting advice."
        ),
        "fact_ids": ["context.home_team", "context.away_team"],
        "doc_ids": ["calibration", "closing_line_value", "data_provenance"],
    })
    doc_ids = [doc_id for para in paragraphs for doc_id in para["doc_ids"]]
    used_facts = sorted({fid for para in paragraphs for fid in para["fact_ids"]})
    return {
        "headline": f"Pre-match pricing: {home} vs {away}",
        "paragraphs": paragraphs,
        "generator": "template",
        "citations": _citations(doc_ids),
        "used_facts": used_facts,
        "disclaimer": "Research only. Not betting advice.",
    }


# ---------------------------------------------------------------------------
# Verifier
# ---------------------------------------------------------------------------
def _numbers_in(text: str) -> list[float]:
    out = []
    for match in NUMBER_RE.finditer(text):
        try:
            out.append(float(match.group(1)))
        except ValueError:
            continue
    return out


def _numbers_in_display(display: str) -> list[float]:
    values = []
    for match in NUMBER_RE.finditer(display):
        try:
            values.append(float(match.group(1)))
        except ValueError:
            continue
    return values


def verify_preview(preview: dict, facts: dict[str, dict]) -> dict:
    """Validate schema, citations, numeric consistency and banned claims."""
    errors: list[str] = []
    checked_numbers = 0
    if not isinstance(preview, dict):
        return {"valid": False, "errors": ["schema: preview must be an object"], "checked_numbers": 0}
    headline = preview.get("headline")
    if not isinstance(headline, str) or not headline.strip():
        errors.append("schema: headline must be a non-empty string")
        headline = ""
    paragraphs = preview.get("paragraphs")
    if not isinstance(paragraphs, list) or not paragraphs:
        errors.append("schema: paragraphs must be a non-empty list")
        paragraphs = []

    all_text = [headline]
    # Headlines carry no citation IDs, so any numeric claim there is unverifiable.
    for token in _numbers_in(headline):
        checked_numbers += 1
        errors.append(f"numeric mismatch: headline contains unverified number {token:g}")
    for i, para in enumerate(paragraphs):
        if not isinstance(para, dict):
            errors.append(f"schema: paragraph {i} must be an object")
            continue
        text = para.get("text")
        fact_ids = para.get("fact_ids")
        doc_ids = para.get("doc_ids")
        if not isinstance(text, str) or not text.strip():
            errors.append(f"schema: paragraph {i} text missing")
            continue
        all_text.append(text)
        if not isinstance(fact_ids, list) or not fact_ids:
            errors.append(f"citation: paragraph {i} must cite at least one fact")
            fact_ids = []
        if not isinstance(doc_ids, list) or not doc_ids:
            errors.append(f"citation: paragraph {i} must cite at least one doc")
            doc_ids = []
        allowed: list[float] = []
        for fid in fact_ids:
            if not isinstance(fid, str) or fid not in facts:
                errors.append(f"citation: invalid or unknown fact id {fid!r}")
            else:
                allowed.extend(_numbers_in_display(str(facts[fid]["display"])))
        for did in doc_ids:
            if not isinstance(did, str) or did not in DOC_INDEX:
                errors.append(f"citation: invalid or unknown doc id {did!r}")
        for token in _numbers_in(text):
            checked_numbers += 1
            if not any(abs(token - a) <= 0.0051 for a in allowed):
                errors.append(f"numeric mismatch: {token:g} is not supported by cited facts in paragraph {i}")
    joined = "\n".join(all_text)
    banned = BANNED_RE.search(joined)
    if banned:
        errors.append(f"banned claim: '{banned.group(0)}'")
    return {"valid": not errors, "errors": errors, "checked_numbers": checked_numbers}


# ---------------------------------------------------------------------------
# Optional OpenAI-compatible provider + preview entrypoint
# ---------------------------------------------------------------------------
class OpenAICompatibleProvider:
    def __init__(self, api_key: str | None = None, base_url: str | None = None, model: str | None = None, timeout: float = 20.0):
        self.api_key = api_key or os.environ.get("LLM_API_KEY", "")
        self.base_url = (base_url or os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1")).rstrip("/")
        self.model = model or os.environ.get("LLM_MODEL", "gpt-4o-mini")
        self.timeout = timeout

    def complete(self, messages: list[dict], **kwargs) -> str:
        payload = {
            "model": self.model, "messages": messages,
            "temperature": kwargs.get("temperature", 0.2),
            "response_format": kwargs.get("response_format", {"type": "json_object"}),
        }
        request = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=self.timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
        return data["choices"][0]["message"]["content"]


def provider_from_env() -> OpenAICompatibleProvider | None:
    if not os.environ.get("LLM_API_KEY"):
        return None
    return OpenAICompatibleProvider()


def _llm_messages(match: dict, facts: dict, docs: list[dict]) -> list[dict]:
    doc_payload = [{"id": d["id"], "title": d["title"], "text": d["text"]} for d in CORPUS]
    fact_payload = {k: v["display"] for k, v in facts.items()}
    user = {
        "match": f"{match['home_team']} vs {match['away_team']} ({match.get('league_name', match.get('league', ''))})",
        "FACTS": fact_payload,
        "DOCS": doc_payload,
        "RETRIEVED": [d["id"] for d in docs],
    }
    return [
        {"role": "system", "content": LLM_SYSTEM_PROMPT},
        {"role": "user", "content": json.dumps(user, ensure_ascii=False)},
    ]


def _parse_provider_output(raw: Any) -> dict:
    if isinstance(raw, dict):
        data = raw
    else:
        text = str(raw).strip()
        if text.startswith("```"):
            text = re.sub(r"^```(?:json)?\s*", "", text)
            text = re.sub(r"\s*```$", "", text)
        data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("provider output is not a JSON object")
    return data


def _finalize_llm(parsed: dict, facts: dict) -> dict:
    paragraphs = parsed.get("paragraphs")
    doc_ids: list[str] = []
    fact_ids: list[str] = []
    if isinstance(paragraphs, list):
        for para in paragraphs:
            if isinstance(para, dict):
                if isinstance(para.get("doc_ids"), list):
                    doc_ids.extend(str(d) for d in para["doc_ids"])
                if isinstance(para.get("fact_ids"), list):
                    fact_ids.extend(str(f) for f in para["fact_ids"] if isinstance(f, str))
    return {
        "headline": parsed.get("headline", ""),
        "paragraphs": paragraphs,
        "generator": "llm",
        "citations": _citations(doc_ids),
        "used_facts": sorted(set(fact_ids)),
        "disclaimer": "Research only. Not betting advice.",
    }


def generate_preview(match: dict, provider: Any | None = None, use_llm: bool | None = None) -> dict:
    """Generate a verified preview, falling back to the grounded template on any failure."""
    facts = build_facts(match)
    docs = retrieve("model probabilities margin removal calibration asian handicap closing line", k=6)
    template = compose_template(match, facts, docs)
    template["verification"] = verify_preview(template, facts)
    if provider is None and use_llm is not False:
        provider = provider_from_env()
    if provider is None:
        return template

    def fallback(reason: str) -> dict:
        result = deepcopy(template)
        result["generator"] = "template_fallback"
        result["fallback_reason"] = reason
        try:
            result["verification"] = verify_preview(result, facts)
        except Exception as exc:  # template should always verify; stay safe if it ever does not
            result["verification"] = {"valid": False, "errors": [f"verification error: {exc}"], "checked_numbers": 0}
        result["rejected_generator"] = "llm"
        return result

    try:
        raw = provider.complete(_llm_messages(match, facts, docs), temperature=0.2, response_format={"type": "json_object"})
    except Exception as exc:  # provider errors and timeouts always fall back
        return fallback(f"provider error: {type(exc).__name__}: {exc}")
    try:
        parsed = _parse_provider_output(raw)
    except Exception as exc:
        return fallback(f"invalid provider JSON: {exc}")
    try:
        candidate = _finalize_llm(parsed, facts)
        report = verify_preview(candidate, facts)
    except Exception as exc:
        return fallback(f"verification error: {type(exc).__name__}: {exc}")
    if not report["valid"]:
        return fallback("verification failed: " + "; ".join(report["errors"]))
    candidate["verification"] = report
    return candidate
