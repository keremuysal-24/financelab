"""Preset peer sets for AEX companies (services/data/peer_sets.json): which members are stored, and how to load the rest."""

import json
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy.orm import Session

from financelab.services.company_valuation import find_company

PEER_SETS_FILE = Path(__file__).parent / "data" / "peer_sets.json"


@dataclass(frozen=True)
class Member:
    ticker: str
    lei: str | None  # set for ESEF (EU) filers, which load by LEI from the command line
    stored: bool
    load: str  # how to load it when it isn't stored


@dataclass(frozen=True)
class PeerSet:
    name: str
    members: list[Member]


def peer_sets(session: Session) -> tuple[str, list[PeerSet]]:
    """(the file's note on where the presets come from, the sets)."""
    data = json.loads(PEER_SETS_FILE.read_text())
    sets = [PeerSet(s["name"], [
        Member(t, lei, find_company(session, t) is not None,
               f"python -m financelab.ingestion.esef {t} {lei}" if lei else "the Fetch button (SEC EDGAR 10-K)")
        for t, lei in s["members"]]) for s in data["sets"]]
    return data["about"], sets
