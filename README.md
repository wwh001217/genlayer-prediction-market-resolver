# Prediction Market Resolver

A GenLayer Intelligent Contract that resolves prediction markets by fetching real-world evidence from the web and using **LLM consensus** to determine the outcome.

## Why This Contract Exists

Prediction markets need decentralized resolution. When a market asks "Will BTC exceed $150k by Dec 31?", someone has to decide whether it happened. Centralized resolvers are trust bottlenecks — a biased or compromised resolver can manipulate outcomes worth millions.

This contract replaces the resolver with **GenLayer's Equivalence Principle**: validators independently fetch evidence from multiple web sources, evaluate the outcome using an LLM, and must reach consensus before the result is finalized on-chain.

## How It Works

```
Anyone creates a market
  │  (question, resolution date, source URLs)
  │
  ▼
After resolution date, anyone triggers resolution
  │
  ▼
┌──────────────────────────────────────────┐
│        Equivalence Principle              │
│                                          │
│  Leader:                                 │
│    1. Fetch ALL source URLs              │
│    2. LLM evaluates evidence → outcome   │
│    3. Returns: outcome, confidence,      │
│       evidence_summary, sources          │
│                                          │
│  Validators:                             │
│    1. Independently fetch + evaluate     │
│    2. Compare:                           │
│       - outcome: EXACT MATCH             │
│       - confidence: within ±15           │
│       - UNRESOLVED gate: if either says  │
│         UNRESOLVED, both must             │
│                                          │
│  If consensus → result stored on-chain   │
│  If not → transaction undetermined       │
└──────────────────────────────────────────┘
  │
  ├── YES → market resolves YES
  ├── NO → market resolves NO
  └── UNRESOLVED → insufficient evidence
```

## Consensus Design

### Outcome — Exact Match

The outcome (`YES` / `NO` / `UNRESOLVED`) must match **exactly** across validators. This is a ternary decision with no room for fuzzy matching — a market either resolved YES, NO, or didn't resolve.

### Confidence — ±15 Tolerance

Confidence is the LLM's estimate of how clear the evidence is (not how likely the event is). Two LLMs assessing the same evidence will have slightly different confidence estimates. ±15 allows for this while catching significant divergence.

### UNRESOLVED Gate

If either validator returns `UNRESOLVED` (insufficient evidence), both must return `UNRESOLVED`. This prevents a confident-but-wrong validator from overriding a cautious one that correctly identified insufficient evidence.

### Multi-Source Evidence

The contract fetches **all** provided source URLs, not just one. This makes resolution more robust — if one source is down or stale, others can provide evidence. The actual URLs used are stored on-chain for transparency.

## Contract API

### Write Methods

| Method | Description |
|---|---|
| `create_market(market_id, question, description, resolution_date, source_urls)` | Create a new market |
| `resolve_market(market_id)` | Trigger AI consensus resolution |
| `dispute_resolution(market_id)` | Re-resolve a disputed market |

### View Methods

| Method | Returns |
|---|---|
| `get_market(market_id)` | Full market state with evidence |
| `get_all_markets()` | Summary of all markets |
| `list_markets()` | Market IDs in creation order |

## Example Usage

```python
contract = PredictionMarketResolver()

contract.create_market(
    market_id="btc-150k-2026",
    question="Will BTC exceed $150,000 USD at any point before Dec 31 2026?",
    description="Resolution based on Coinbase spot price. Any single candle touching $150k counts.",
    resolution_date="2026-12-31T23:59:59Z",
    source_urls=[
        "https://api.coinbase.com/v2/prices/BTC-USD/spot",
        "https://www.coindesk.com/price/bitcoin/",
        "https://coinmarketcap.com/currencies/bitcoin/",
    ],
)

# After Dec 31 2026, anyone can trigger resolution
contract.resolve_market("btc-150k-2026")

# Result stored on-chain:
# {
#   "outcome": "YES",
#   "confidence": 92,
#   "evidence_summary": "Multiple sources confirm BTC reached $152k on Dec 15...",
#   "evidence_sources": ["https://coinmarketcap.com/...", ...]
# }
```

## Design Decisions

### Why multiple source URLs?
Single-source resolution is fragile — the source could be down, stale, or manipulated. Multi-source fetching makes resolution robust and lets validators cross-reference.

### Why store evidence on-chain?
Transparency. Market participants can verify *why* the market resolved the way it did, which sources were used, and what the LLM's reasoning was. This builds trust in the resolution system.

### Why allow anyone to trigger resolution?
Prediction markets work best when resolution is permissionless. If only the creator could resolve, they could delay resolution strategically. Anyone-can-resolve ensures markets resolve promptly after the resolution date.

### Why not use `strict_eq`?
The outcome is exact-matched, but the full result includes confidence and evidence summary, which are subjective. A custom validator gives us exact match on outcome + tolerance on confidence, which `strict_eq` can't do.

## File Structure

```
pmr/
├── prediction_market_resolver.py   # The Intelligent Contract
├── test_prediction_market_resolver.py  # Unit tests
└── README.md
```
