"""Curated sector peer resolver with SEC SIC fallback and manual ticker override."""

from __future__ import annotations

from dataclasses import dataclass

from valuation.ingestion.sec_client import SECClient


@dataclass(frozen=True)
class PeerResolution:
    """Resolved peer tickers alongside source metadata and fallback warning."""

    peers: list[str]
    source: str  # "manual_override" | "curated_cluster" | "sec_sic_group" | "generic_largecap_fallback"
    warning: str | None = None

# Curated institutional peer groups (US-domiciled 10-K/10-Q SEC filers so Comps stay 100% SEC-audited)
PEER_CLUSTERS: list[list[str]] = [
    # Mega-Cap Tech / Consumer Tech Ecosystems
    ["AAPL", "MSFT", "GOOGL", "META", "AMZN", "ORCL"],
    # Warehouse Club / Big-Box & Grocery Retail
    ["COST", "WMT", "TGT", "BJ", "KR", "DG"],
    # Enterprise Software & Cloud
    ["MSFT", "ORCL", "CRM", "ADBE", "NOW", "INTU"],
    # Semiconductors
    ["NVDA", "AMD", "AVGO", "QCOM", "TXN", "INTC"],
    # E-Commerce & Digital Retail
    ["AMZN", "EBAY", "ETSY", "W", "HD", "WMT"],
    # Consumer Beverages & Staples
    ["KO", "PEP", "MNST", "MDLZ", "PG", "CL"],
    # Pharmaceuticals
    ["LLY", "JNJ", "PFE", "MRK", "ABBV", "BMY"],
    # Payments & Fintech Networks
    ["V", "MA", "PYPL", "AXP", "FIS", "FI"],
    # Electric & Legacy Autos
    ["TSLA", "GM", "F", "RIVN", "APTV", "LEA"],
    # Integrated Energy
    ["XOM", "CVX", "COP", "EOG", "MPC", "PSX"],
    # Aerospace & Defense
    ["LMT", "RTX", "NOC", "GD", "LHX", "BA"],
    # Telecom
    ["T", "VZ", "TMUS", "CMCSA", "CHTR"],
    # Streaming & Media
    ["NFLX", "DIS", "WBD", "PARA", "ROKU", "CMCSA"],
    # Quick Service Restaurants
    ["MCD", "SBUX", "CMG", "YUM", "DPZ", "QSR"],
    # Home Improvement & Specialty Retail
    ["HD", "LOW", "TSCO", "BBY", "AZO", "ORLY"],
]

# Explicit primary peer sets for anchor tickers (cleanest Wall Street comps grouping)
EXPLICIT_PEERS: dict[str, list[str]] = {
    "AAPL": ["MSFT", "GOOGL", "META", "AMZN", "DELL", "HPQ"],
    "MSFT": ["ORCL", "CRM", "ADBE", "NOW", "GOOGL", "INTU"],
    "COST": ["WMT", "TGT", "BJ", "KR", "DG"],
    "GOOGL": ["META", "MSFT", "AMZN", "NFLX", "SNAP"],
    "AMZN": ["WMT", "COST", "MSFT", "EBAY", "TGT"],
    "NVDA": ["AMD", "AVGO", "QCOM", "INTC", "TXN"],
    "META": ["GOOGL", "SNAP", "PINS", "NFLX", "MSFT"],
    "TSLA": ["GM", "F", "RIVN", "LCID", "APTV"],
}

# Fallback pools keyed by 2-digit SEC SIC major group
SIC_FALLBACK_PEERS: dict[str, list[str]] = {
    "35": ["AAPL", "DELL", "HPQ", "NVDA", "TXN", "IBM"],  # Industrial & Computer Equipment
    "36": ["NVDA", "AMD", "AVGO", "QCOM", "TXN", "INTC"],  # Electronic & Electrical Equipment
    "37": ["GM", "F", "TSLA", "LMT", "RTX", "DE"],  # Transportation Equipment
    "28": ["JNJ", "PFE", "MRK", "ABBV", "PG", "CL"],  # Chemicals & Pharma
    "20": ["KO", "PEP", "MDLZ", "GIS", "KHC", "HSY"],  # Food & Beverages
    "53": ["WMT", "COST", "TGT", "DG", "DLTR", "M"],  # General Merchandise Stores
    "54": ["KR", "COST", "WMT", "SFM", "ACI", "TGT"],  # Food Stores
    "52": ["HD", "LOW", "TSCO", "FND", "WSM"],  # Building Materials / Home Improvement
    "58": ["MCD", "SBUX", "CMG", "YUM", "DPZ"],  # Eating & Drinking Places
    "59": ["AMZN", "CVS", "WBA", "ULTA", "AZO", "ORLY"],  # Misc Retail
    "73": ["MSFT", "ORCL", "CRM", "ADBE", "NOW", "GOOGL"],  # Business Services / Software
    "48": ["VZ", "T", "TMUS", "CMCSA", "CHTR"],  # Communications
    "13": ["XOM", "CVX", "COP", "EOG", "OXY"],  # Oil & Gas
    "29": ["XOM", "CVX", "MPC", "VLO", "PSX"],  # Petroleum Refining
}


class PeerResolver:
    """Resolves 4-6 SEC-filing peers for a ticker with manual override support."""

    def __init__(self, sec_client: SECClient) -> None:
        self.sec_client = sec_client

    def resolve_peers(
        self,
        ticker: str,
        sic: str | None = None,
        manual_override: list[str] | None = None,
        max_peers: int = 6,
    ) -> list[str]:
        return self.resolve_peers_detailed(
            ticker=ticker,
            sic=sic,
            manual_override=manual_override,
            max_peers=max_peers,
        ).peers

    def resolve_peers_detailed(
        self,
        ticker: str,
        sic: str | None = None,
        manual_override: list[str] | None = None,
        max_peers: int = 6,
    ) -> PeerResolution:
        target = SECClient.normalize_ticker(ticker)

        if manual_override:
            cleaned: list[str] = []
            seen: set[str] = {target}
            for p in manual_override:
                pn = SECClient.normalize_ticker(p)
                if pn and pn not in seen:
                    seen.add(pn)
                    cleaned.append(pn)
            return PeerResolution(peers=cleaned[:10], source="manual_override", warning=None)

        candidates: list[str] = []
        source = "curated_cluster"
        warning: str | None = None

        if target in EXPLICIT_PEERS:
            candidates = list(EXPLICIT_PEERS[target])
        else:
            for cluster in PEER_CLUSTERS:
                if target in cluster:
                    candidates = [t for t in cluster if t != target]
                    break

        if not candidates and sic and len(sic) >= 2:
            major = sic[:2]
            if major in SIC_FALLBACK_PEERS:
                candidates = [t for t in SIC_FALLBACK_PEERS[major] if t != target]
                source = "sec_sic_group"

        if not candidates:
            candidates = [t for t in ["MSFT", "AAPL", "WMT", "JNJ", "PG", "HON"] if t != target]
            source = "generic_largecap_fallback"
            warning = (
                f"Unmapped SIC code ({sic or 'N/A'}) for {target}: generic large-cap baseline peers "
                "were loaded. Replace with true sector peers before relying on Comps multiples or "
                "the DCF exit multiple."
            )

        # Validate each candidate exists in SEC EDGAR ticker map
        tmap = self.sec_client.get_ticker_map()
        valid: list[str] = []
        seen = {target}
        for c in candidates:
            cn = SECClient.normalize_ticker(c)
            if cn not in seen and cn in tmap:
                seen.add(cn)
                valid.append(cn)
            if len(valid) >= max_peers:
                break
        return PeerResolution(peers=valid, source=source, warning=warning)
