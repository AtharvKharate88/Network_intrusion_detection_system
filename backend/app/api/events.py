from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.database import SessionLocal
from datetime import datetime, timezone, timedelta
from sqlalchemy import func
from app.db.models import NetworkEvent, BehavioralAlert
from app.schemas.event import EventCreate, EventResponse

router = APIRouter(prefix="/api/events", tags=["Events"])


def get_db():
    db = SessionLocal()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@router.post("", response_model=EventResponse, status_code=201)
def create_event(
    event: EventCreate,
    db: Session = Depends(get_db),
):
    event_data = event.model_dump()
    for field in ("source_ip", "destination_ip"):
        if event_data[field] is not None:
            event_data[field] = str(event_data[field])
    db_event = NetworkEvent(**event_data)

    db.add(db_event)

    try:
        db.commit()
        db.refresh(db_event)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="An event with this flow_id already exists.",
        )

    return db_event


@router.get("", response_model=list[EventResponse])
def list_events(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    provenance: str | None = None,
    order: str = Query(default="newest", pattern="^(newest|oldest|confidence)$"),
    hours: int = Query(default=0, ge=0, le=8760),
    search: str | None = Query(default=None, max_length=100),
    predicted_class: str | None = Query(default=None, min_length=1),
    alert: bool | None = None,
    source_ip: str | None = Query(default=None, min_length=1),
    destination_ip: str | None = Query(default=None, min_length=1),
    db: Session = Depends(get_db),
):
    statement = (
        select(NetworkEvent)
        .order_by(NetworkEvent.created_at.asc() if order == "oldest" else NetworkEvent.confidence.desc() if order == "confidence" else NetworkEvent.created_at.desc(), NetworkEvent.id.desc())
        .limit(limit).offset(offset)
    )
    if hours:
        statement = statement.where(NetworkEvent.created_at >= datetime.now(timezone.utc)-timedelta(hours=hours))
    if provenance:
        statement = statement.where(NetworkEvent.provenance == provenance)
    if search:
        from sqlalchemy import or_
        statement = statement.where(or_(*[column.contains(search, autoescape=True) for column in
            (NetworkEvent.flow_id, NetworkEvent.source_ip, NetworkEvent.destination_ip, NetworkEvent.predicted_class)]))
    if predicted_class:
        statement = statement.where(
            NetworkEvent.predicted_class == predicted_class
        )
    if alert is not None:
        statement = statement.where(NetworkEvent.alert == alert)
    if source_ip:
        statement = statement.where(NetworkEvent.source_ip == source_ip)
    if destination_ip:
        statement = statement.where(NetworkEvent.destination_ip == destination_ip)

    return db.scalars(statement).all()


@router.get("/stats")
def event_stats(db: Session = Depends(get_db)):
    """Return dashboard aggregates from persisted events."""

    distribution = dict(db.execute(select(NetworkEvent.predicted_class, func.count()).group_by(NetworkEvent.predicted_class)).all())
    total = sum(distribution.values())
    return {"total_events": total,
            "total_alerts": db.scalar(select(func.count()).select_from(NetworkEvent).where(NetworkEvent.alert.is_(True))),
            "attack_events": total - distribution.get("Normal", 0),
            "normal_events": distribution.get("Normal", 0), "attack_distribution": distribution}

@router.get("/live")
def live_summary(db: Session = Depends(get_db)):
    live = NetworkEvent.flow_id.startswith("capture-live-")
    cutoff_date = datetime.now(timezone.utc) - timedelta(seconds=60)
    last = db.scalar(select(func.max(NetworkEvent.created_at)).where(live))
    live = live & (NetworkEvent.created_at >= cutoff_date)
    events = select(NetworkEvent).where(live).order_by(NetworkEvent.id.desc())
    newest = db.scalars(events.limit(20)).all()
    flagged = db.scalars(events.where(NetworkEvent.alert.is_(True)).limit(1)).first()
    scans = select(BehavioralAlert).where(BehavioralAlert.session_id.startswith("live-"))
    scan = db.scalars(scans.order_by(BehavioralAlert.observed_at.desc()).limit(1)).first()
    cutoff = datetime.now(timezone.utc).timestamp() - 60

    def epoch(date):
        return (date if date.tzinfo else date.replace(tzinfo=timezone.utc)).timestamp()

    signals = []
    if flagged:
        signals.append((epoch(flagged.created_at), flagged.predicted_class + " (AI)"))
    if scan:
        signals.append((epoch(scan.observed_at), "Suspected PortScan (behavioral)"))
    recent, label = max(signals, default=(0, None))
    active = bool(newest and epoch(newest[0].created_at) >= cutoff)
    windows = {e.flow_id.rsplit("-", 1)[0] for e in newest}
    sessions = {prefix.split("-traffic_")[0].removeprefix("capture-") for prefix in windows}
    associated = {}
    if sessions:
        files = {prefix.split("-traffic_", 1)[1] for prefix in windows if "-traffic_" in prefix}
        for alert in db.scalars(scans.where(BehavioralAlert.session_id.in_(sessions),
                BehavioralAlert.capture_file.in_(["traffic_" + f + ".pcap" for f in files]))):
            prefix = "capture-" + alert.session_id + "-" + alert.capture_file.removesuffix(".pcap")
            associated.setdefault(prefix, []).append(alert)
    rows = []
    for event in newest:
        matches = associated.get(event.flow_id.rsplit("-", 1)[0], [])
        related = any(a.source_ip == event.source_ip and a.destination_ip == event.destination_ip
                      and event.destination_port in a.destination_ports for a in matches)
        rows.append({**EventResponse.model_validate(event).model_dump(),
                     "created_at": event.created_at if event.created_at.tzinfo else event.created_at.replace(tzinfo=timezone.utc),
                     "behavior": "Suspected PortScan (candidate)" if related else
                                 "Suspected PortScan elsewhere in window" if matches else None})
    status = (
        "AI prediction signal observed"
        if recent >= cutoff and label and label.endswith("(AI)")
        else "Behavioral scan signal observed"
        if recent >= cutoff
        else "Flows received; no non-Normal AI prediction or scan signal"
        if active
        else "Waiting for live traffic"
    )
    return {"status": status,
            "total": db.scalar(select(func.count()).select_from(NetworkEvent).where(live)),
            "flagged": db.scalar(select(func.count()).select_from(NetworkEvent).where(live, NetworkEvent.alert.is_(True))),
            "latest": label if recent >= cutoff else None,
            "last_report_at": (last if last.tzinfo else last.replace(tzinfo=timezone.utc)) if last else None,
            "window_seconds": 60, "events": rows}


@router.get("/quality")
def quality(db: Session = Depends(get_db)):
    condition = NetworkEvent.predicted_class == "Reconnaissance"
    def grouped(column):
        return [{"value": value, "count": count} for value, count in db.execute(
            select(column, func.count()).where(condition).group_by(column).order_by(func.count().desc()).limit(50))]
    from app.services.predictor import model_info
    return {"active_model": model_info(), "by_source": grouped(NetworkEvent.source_ip), "by_destination": grouped(NetworkEvent.destination_ip),
            "by_model": grouped(NetworkEvent.model_version), "by_provenance": grouped(NetworkEvent.provenance),
            "by_review": grouped(NetworkEvent.review_status),
            "limitation": "Analyst review is not verified training ground truth. Unlabelled traffic has no measured false-positive rate."}


@router.get("/{event_id}")
def event_detail(event_id: int, db: Session = Depends(get_db)):
    event = db.get(NetworkEvent, event_id)
    if event is None:
        raise HTTPException(404, "Event not found")
    return {**EventResponse.model_validate(event).model_dump(), "features": event.features, "feature_contract": event.feature_contract}


from pydantic import BaseModel
from typing import Literal
class Review(BaseModel):
    status: Literal["unreviewed", "confirmed_suspicious", "reviewed_benign", "inconclusive"]

@router.patch("/{event_id}/review")
def review(event_id: int, body: Review, request: Request, db: Session = Depends(get_db)):
    from app.api.demo import local_control
    local_control(request)
    event = db.get(NetworkEvent, event_id)
    if event is None:
        raise HTTPException(404, "Event not found")
    event.review_status = body.status
    db.commit()
    return {"id": event.id, "review_status": event.review_status}
