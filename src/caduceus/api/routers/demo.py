"""The public demo: its banner and guided tour, and starting a visitor's copy of the cases over."""

from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, HTTPException

from caduceus.api.dependencies import LiveDep, SignedIn
from caduceus.api.sandboxes import Live
from caduceus.tour import tour
from caduceus.words import unless_today

DEMO_RESET_COOLDOWN = timedelta(minutes=1)

router = APIRouter()


@router.get("/demo")
def demo_info(live: LiveDep) -> dict:
    """Tells the UI whether to show the demo banner. Says nothing in a real deployment."""
    if not live.demo:
        return {"demo": False}
    return {"demo": True, "reset_every_hours": live.reset_every.total_seconds() / 3600,
            "last_reset_at": live.last_reset.isoformat(),
            "next_reset_at": (live.last_reset + live.reset_every).isoformat(),
            "records_as_of": records_as_of(live),
            "tour": tour(live.svc, live.presenter)}


def records_as_of(live: Live) -> str | None:
    """The day the synthetic records stop, which every case is checked as of, once that day has passed. A case started
    from the EHR is read as of its own day, so the earliest is the dataset's."""
    days = [date.fromisoformat(c.as_of) for c in live.svc.cases.all()]
    return unless_today(min(days), live.now(), live.svc.tz) if days else None


@router.post("/demo/reset")
def demo_reset(who: SignedIn, live: LiveDep) -> dict:
    if not live.demo:
        raise HTTPException(404, "Not found.")
    if live.now() - live.last_reset < DEMO_RESET_COOLDOWN:
        raise HTTPException(429, "The demo was reset less than a minute ago. Try again shortly.")
    live.reset()
    return demo_info(live)
