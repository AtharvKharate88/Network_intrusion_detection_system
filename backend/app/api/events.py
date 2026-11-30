from fastapi import APIRouter, Depends, HTTPException, Query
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
    predicted_class: str | None = Query(default=None, min_length=1),
    alert: bool | None = None,
    source_ip: str | None = Query(default=None, min_length=1),
    destination_ip: str | None = Query(default=None, min_length=1),
    db: Session = Depends(get_db),
):
    statement = (
        select(NetworkEvent)
        .order_by(NetworkEvent.created_at.desc())
        .limit(limit)
    )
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

    events = db.scalars(select(NetworkEvent)).all()
    distribution: dict[str, int] = {}
    for event in events:
        distribution[event.predicted_class] = (
            distribution.get(event.predicted_class, 0) + 1
        )

    return {
        "total_events": len(events),
        "total_alerts": sum(event.alert for event in events),
        "attack_events": sum(event.predicted_class != "Normal" for event in events),
        "normal_events": sum(event.predicted_class == "Normal" for event in events),
        "attack_distribution": distribution,
    }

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
