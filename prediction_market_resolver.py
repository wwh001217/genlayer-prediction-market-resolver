# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }

"""
Prediction Market Resolver — A GenLayer Intelligent Contract that resolves
prediction markets by fetching real-world evidence from the web and using
LLM consensus to determine the outcome.

This contract is useful for any prediction market platform that needs
decentralized, transparent resolution of "will X happen by date Y?" questions.
Instead of a single oracle or centralized resolver, GenLayer validators
independently fetch evidence, evaluate the outcome, and must agree.

Consensus design:
  - Outcome (YES / NO / UNRESOLVED) must match EXACTLY across validators
  - Validators fetch from MULTIPLE web sources for robustness
  - Source URLs are part of the on-chain result for transparency
  - If evidence is insufficient or contradictory, outcome is UNRESOLVED

Use cases:
  - Prediction market platforms (Polymarket-style)
  - Insurance parametric triggers
  - Any "did real-world event X happen?" verification
"""

import genlayer as gl
import json
import typing


# ─── Constants ────────────────────────────────────────────────────

OUTCOME_YES = "YES"
OUTCOME_NO = "NO"
OUTCOME_UNRESOLVED = "UNRESOLVED"

STATUS_OPEN = "OPEN"
STATUS_RESOLVED = "RESOLVED"
STATUS_DISPUTED = "DISPUTED"

ALLOWED_OUTCOMES = [OUTCOME_YES, OUTCOME_NO, OUTCOME_UNRESOLVED]


# ─── Storage Types ────────────────────────────────────────────────

class Market:
    """A single prediction market question."""
    question: str
    description: str
    resolution_date: str          # ISO 8601 date string
    source_urls: typing.List[str] # web sources validators will fetch
    outcome: str                  # OUTCOME_* constant
    evidence_summary: str         # LLM-generated summary of evidence
    evidence_sources: typing.List[str]  # URLs actually used
    confidence: int               # 0-100, LLM confidence in the outcome
    status: str                   # STATUS_* constant
    creator: str
    resolver: str                 # who triggered resolution


# ─── Contract ─────────────────────────────────────────────────────

class PredictionMarketResolver(gl.Contract):
    """
    Decentralized prediction market resolver using GenLayer consensus.

    Flow:
      1. Anyone creates a market (question, resolution date, source URLs)
      2. After the resolution date, anyone triggers resolution
      3. Validators independently:
         a. Fetch each source URL
         b. Evaluate whether the answer is YES, NO, or UNRESOLVED
         c. Return structured result with evidence
      4. Equivalence Principle: outcome must match exactly
      5. Result is stored on-chain with evidence for transparency
      6. Disputes re-trigger resolution with fresh validators
    """

    markets: dict[str, Market]
    market_order: typing.List[str]
    admin: str

    def __init__(self):
        self.admin = gl.message.sender
        self.markets = {}
        self.market_order = []

    # ──────────────────────────────────────────────────────────────
    #  Market Creation
    # ──────────────────────────────────────────────────────────────

    @gl.public.write
    def create_market(
        self,
        market_id: str,
        question: str,
        description: str,
        resolution_date: str,
        source_urls: typing.List[str],
    ):
        """
        Create a new prediction market.

        Args:
            market_id: Unique identifier for this market.
            question: The yes/no question to resolve (e.g., "Will BTC exceed $150k by Dec 31 2026?").
            description: Additional context about how to interpret the question.
            resolution_date: ISO 8601 date after which the market can be resolved.
            source_urls: List of web URLs validators should fetch for evidence.
        """
        if not question or not resolution_date or not source_urls:
            raise gl.vm.UserError("question, resolution_date, and source_urls are required")
        if len(source_urls) < 1:
            raise gl.vm.UserError("At least one source URL is required")
        if market_id in self.markets:
            raise gl.vm.UserError("Market ID already exists")

        m = Market()
        m.question = question
        m.description = description
        m.resolution_date = resolution_date
        m.source_urls = source_urls
        m.outcome = ""
        m.evidence_summary = ""
        m.evidence_sources = []
        m.confidence = 0
        m.status = STATUS_OPEN
        m.creator = gl.message.sender
        m.resolver = ""

        self.markets[market_id] = m
        self.market_order.append(market_id)

    # ──────────────────────────────────────────────────────────────
    #  Resolution — the core consensus logic
    # ──────────────────────────────────────────────────────────────

    @gl.public.write
    def resolve_market(self, market_id: str):
        """
        Trigger resolution of a market. After the resolution date, anyone
        can call this. Validators will independently fetch evidence and
        determine the outcome using the Equivalence Principle.

        Consensus checks:
          - outcome must match EXACTLY (YES / NO / UNRESOLVED)
          - confidence must be within ±15 points
          - Gate: if either says UNRESOLVED, both must say UNRESOLVED
            (insufficient evidence should not be overridden by a confident guess)

        Args:
            market_id: Which market to resolve.
        """
        if market_id not in self.markets:
            raise gl.vm.UserError("Unknown market")

        m = self.markets[market_id]
        if m.status == STATUS_RESOLVED:
            raise gl.vm.UserError("Market already resolved")

        # Snapshot inputs before nondet block
        question = m.question
        description = m.description
        resolution_date = m.resolution_date
        source_urls = list(m.source_urls)

        def leader_fn():
            # Fetch ALL source URLs for robust evidence
            evidence_chunks = []
            for url in source_urls:
                try:
                    web_data = gl.nondet.web.get(url)
                    evidence_chunks.append({
                        "url": url,
                        "content": web_data.body[:5000]  # truncate for prompt size
                    })
                except Exception:
                    evidence_chunks.append({"url": url, "content": "[FETCH FAILED]"})

            prompt = f"""You are a prediction market resolver. Your job is to determine
whether the following question has resolved to YES, NO, or is UNRESOLVED due to
insufficient evidence.

## Question
{question}

## Additional Context
{description}

## Resolution Date
The market can be resolved on or after: {resolution_date}

## Evidence from Web Sources
"""
            for i, chunk in enumerate(evidence_chunks):
                prompt += f"\n### Source {i+1}: {chunk['url']}\n{chunk['content']}\n"

            prompt += f"""
## Your Task
Based on the evidence above, determine the outcome.

Return ONLY valid JSON (no markdown, no text outside JSON):
{{
    "outcome": "YES" or "NO" or "UNRESOLVED",
    "confidence": <integer 0-100>,
    "evidence_summary": "2-3 sentence explanation citing the evidence",
    "evidence_sources": ["urls that were most relevant"]
}}

Rules:
- YES: the event described in the question HAS occurred
- NO: the event has NOT occurred (or the opposite has occurred)
- UNRESOLVED: evidence is insufficient, contradictory, or the resolution
  date hasn't passed yet
- Confidence reflects how clear the evidence is, not how likely the event is
- If all sources failed to fetch, return UNRESOLVED with confidence 0
"""
            response = gl.nondet.exec_prompt(prompt)
            return json.loads(response)

        def validator_fn(leader_result) -> bool:
            if not isinstance(leader_result, gl.vm.Return):
                return False

            leader_data = leader_result.calldata

            # Structural validation
            if not isinstance(leader_data, dict):
                return False
            if leader_data.get("outcome") not in ALLOWED_OUTCOMES:
                return False
            conf = leader_data.get("confidence")
            if not isinstance(conf, (int, float)) or not (0 <= conf <= 100):
                return False

            # Independent re-evaluation
            validator_data = leader_fn()

            # 1. Outcome must match EXACTLY
            if leader_data["outcome"] != validator_data["outcome"]:
                return False

            # 2. Confidence within ±15 (subjective estimate)
            leader_conf = leader_data["confidence"]
            validator_conf = validator_data["confidence"]
            conf_close = abs(leader_conf - validator_conf) <= 15

            # 3. Gate: UNRESOLVED is a special outcome
            # If either says UNRESOLVED, both must say UNRESOLVED
            # (already enforced by exact match on outcome, but be explicit)
            if leader_data["outcome"] == OUTCOME_UNRESOLVED:
                return validator_data["outcome"] == OUTCOME_UNRESOLVED

            return conf_close

        result = gl.vm.run_nondet_unsafe(leader_fn, validator_fn)

        # Apply result (deterministic, post-consensus)
        m.outcome = result["outcome"]
        m.confidence = int(result.get("confidence", 0))
        m.evidence_summary = result.get("evidence_summary", "")
        m.evidence_sources = result.get("evidence_sources", [])
        m.status = STATUS_RESOLVED
        m.resolver = gl.message.sender

    # ──────────────────────────────────────────────────────────────
    #  Dispute
    # ──────────────────────────────────────────────────────────────

    @gl.public.write
    def dispute_resolution(self, market_id: str):
        """
        Dispute a resolved market. This re-triggers resolution with
        fresh validators. The market goes back to OPEN status.

        Args:
            market_id: Which market to dispute.
        """
        if market_id not in self.markets:
            raise gl.vm.UserError("Unknown market")

        m = self.markets[market_id]
        if m.status != STATUS_RESOLVED:
            raise gl.vm.UserError("Can only dispute a resolved market")

        m.status = STATUS_DISPUTED
        # Re-trigger resolution
        m.status = STATUS_OPEN
        # Call resolution again
        self.resolve_market(market_id)

    # ──────────────────────────────────────────────────────────────
    #  Views
    # ──────────────────────────────────────────────────────────────

    @gl.public.view
    def get_market(self, market_id: str) -> dict:
        """Return the full state of a market."""
        if market_id not in self.markets:
            raise gl.vm.UserError("Unknown market")
        m = self.markets[market_id]
        return {
            "question": m.question,
            "description": m.description,
            "resolution_date": m.resolution_date,
            "source_urls": m.source_urls,
            "outcome": m.outcome,
            "confidence": m.confidence,
            "evidence_summary": m.evidence_summary,
            "evidence_sources": m.evidence_sources,
            "status": m.status,
            "creator": m.creator,
            "resolver": m.resolver,
        }

    @gl.public.view
    def get_all_markets(self) -> typing.List[dict]:
        """Return summary of all markets."""
        result = []
        for mid in self.market_order:
            m = self.markets[mid]
            result.append({
                "market_id": mid,
                "question": m.question,
                "outcome": m.outcome,
                "status": m.status,
                "confidence": m.confidence,
            })
        return result

    @gl.public.view
    def list_markets(self) -> typing.List[str]:
        """Return all market IDs in creation order."""
        return self.market_order
