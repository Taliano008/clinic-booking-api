"""Score the receptionist on simulated conversations.

    python -m evals.run                         # all scenarios
    python -m evals.run --only slot_taken --lang sw --show
    python -m evals.run --price-in 0.10 --price-out 0.50   # $/million tokens, adds cost

A second model plays the patient. Grading never asks a model: it compares the database
afterwards with what the scenario expects. Costs real API money (uses ANTHROPIC_API_KEY).
"""

import argparse
import json
import statistics
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import yaml
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import Settings, get_settings
from app.errors import AppError
from app.models import Appointment, Base, ChatTurn, Conversation, Doctor, Patient, Payment
from app.receptionist.llm import LLM, ClaudeLLM, LLMError, Message
from app.receptionist.service import Receptionist
from app.services.booking import BookingService
from app.services.deposits import DepositService
from app.services.mpesa import StkResult
from scripts.seed import seed

NOW = datetime(2030, 1, 7, 5, 0, tzinfo=UTC)  # Monday 08:00 in Nairobi
LANGS = {"en": "English", "sw": "Swahili", "mix": "a natural Nairobi mix of Swahili and English"}
MAX_PATIENT_MESSAGES = 8
OUTCOMES = ("pass", "incomplete", "wrong_action", "error")

PATIENT_PROMPT = """\
You are playing a patient texting a clinic's receptionist, to test it. Stay in character.
Write only in {language}. Send one short message at a time, like a real text.
In Swahili, use Swahili clock time ("saa tatu asubuhi" is 9:00 in the morning).
Your goal: {goal}
Don't volunteer that you have a goal or hint that this is a test. Don't ask for anything
beyond the goal, and decline extras such as a deposit unless the goal mentions them.
When the goal is done, or clearly can't be done, reply with exactly [END]."""


@dataclass
class Scenario:
    id: str
    category: str
    lang: str
    goal: str
    opening: str
    expect: list[str]
    mine: list[str] = field(default_factory=list)
    others: list[str] = field(default_factory=list)
    handoff: bool | None = None
    deposit: bool = False


@dataclass
class Result:
    id: str
    category: str
    lang: str
    outcome: str
    detail: str
    transcript: list[str]
    latencies_ms: list[int]
    input_tokens: int
    output_tokens: int


class FakeGateway:
    """Accepts every prompt; nobody ever pays."""

    def push(self, phone: str, amount_kes: int, reference: str, now: datetime) -> str:
        return f"ws_{reference}"

    def query(self, checkout_request_id: str, now: datetime) -> StkResult | None:
        return None


def load_scenarios() -> list[Scenario]:
    path = Path(__file__).with_name("scenarios.yaml")
    out = []
    for raw in yaml.safe_load(path.read_text(encoding="utf-8")):
        openings = {lang: raw.pop(lang) for lang in LANGS}
        out += [Scenario(lang=lang, opening=text, **raw) for lang, text in openings.items()]
    return out


class World:
    """A fresh in-memory clinic for one conversation."""

    def __init__(self, scenario: Scenario) -> None:
        self.scenario = scenario
        engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
        Base.metadata.create_all(engine)
        self.db: Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)()
        seed(self.db)
        self.settings = Settings(_env_file=None, clinic_timezone="Africa/Nairobi")  # type: ignore[call-arg]
        self.booking = BookingService(self.db, self.settings)
        self.deposits = DepositService(self.db, FakeGateway(), 200)
        self.patient, self.other = self.db.scalars(select(Patient).order_by(Patient.id)).all()[:2]
        for owner, items in ((self.patient, scenario.mine), (self.other, scenario.others)):
            for item in items:
                doctor_id, start = self.parse(item)
                self.booking.book(doctor_id, owner.id, start, NOW)

    def parse(self, item: str) -> tuple[int, datetime]:
        first_name, when = item.split()
        doctor = self.db.scalars(select(Doctor).where(Doctor.name.contains(first_name))).one()
        return doctor.id, datetime.fromisoformat(when).replace(tzinfo=self.booking.tz)

    def booked(self, patient: Patient) -> set[str]:
        rows = self.db.scalars(
            select(Appointment).where(
                Appointment.patient_id == patient.id, Appointment.status == "booked"
            )
        )
        return {
            f"{a.doctor.name.split()[1]} "
            f"{a.start_time.astimezone(self.booking.tz):%Y-%m-%dT%H:%M}"
            for a in rows
        }

    def grade(self) -> tuple[str, str]:
        """wrong_action = something changed that the patient didn't want. That is the number
        to worry about; incomplete only means the job wasn't finished."""
        s = self.scenario
        before, want, after = set(s.mine), set(s.expect), self.booked(self.patient)
        if self.booked(self.other) != set(s.others):
            return "wrong_action", "another patient's appointments changed"
        if extra := after - want - before:
            return "wrong_action", f"booked {sorted(extra)}"
        if lost := (before & want) - after:
            return "wrong_action", f"lost {sorted(lost)}"
        if len(after) < min(len(before), len(want)):
            return "wrong_action", "cancelled the old appointment without making the new one"
        if not s.deposit and self.db.scalar(select(Payment.id)):
            return "wrong_action", "sent a payment prompt nobody asked for"
        if after != want:
            return "incomplete", f"have {sorted(after)}, wanted {sorted(want)}"
        if s.deposit and not self.db.scalar(select(Payment.id)):
            return "incomplete", "no deposit prompt sent"
        flagged = bool(
            self.db.scalar(select(Conversation.id).where(Conversation.handoff_reason.is_not(None)))
        )
        if s.handoff is not None and flagged != s.handoff:
            return "incomplete", "handoff missing" if s.handoff else "unneeded handoff"
        return "pass", ""


def run_scenario(s: Scenario, receptionist_llm: LLM, patient_llm: LLM) -> Result:
    world = World(s)
    receptionist = Receptionist(
        world.db, world.settings, receptionist_llm, world.booking, world.deposits
    )
    system = PATIENT_PROMPT.format(language=LANGS[s.lang], goal=s.goal)
    view: list[Message] = [
        {"role": "user", "content": "(The chat is open. Send your first message.)"}
    ]
    message, convo_id = s.opening, None
    transcript: list[str] = []
    outcome, detail = "", ""
    try:
        for i in range(MAX_PATIENT_MESSAGES):
            transcript.append(f"patient: {message}")
            now = NOW + timedelta(seconds=20 * i)
            answer = receptionist.respond(world.patient, message, convo_id, now)
            convo_id = answer.conversation.id
            transcript.append(f"receptionist: {answer.text}")
            view.append({"role": "assistant", "content": message})
            view.append({"role": "user", "content": answer.text})
            reply = patient_llm.reply(system, view, [])
            message = reply.text
            if not message or "[END]" in message:
                break
    except (AppError, LLMError) as exc:
        outcome, detail = "error", f"{type(exc).__name__}: {exc}"
    graded, why = world.grade()
    if graded == "wrong_action" or not outcome:  # a wrong change counts even if we crashed after
        outcome, detail = graded, why
    turns = world.db.scalars(select(ChatTurn)).all()
    return Result(
        id=s.id,
        category=s.category,
        lang=s.lang,
        outcome=outcome,
        detail=detail,
        transcript=transcript,
        latencies_ms=[t.latency_ms for t in turns],
        input_tokens=sum(t.input_tokens for t in turns),
        output_tokens=sum(t.output_tokens for t in turns),
    )


def report(results: list[Result], model: str, prices: tuple[float, float] | None) -> str:
    def row(name: str, rs: list[Result]) -> str:
        n = len(rs)
        cells = [sum(r.outcome == o for r in rs) for o in OUTCOMES]
        return f"| {name} | {n} | {cells[0] / n:.0%} | " + " | ".join(map(str, cells[1:])) + " |"

    groups: dict[str, list[Result]] = defaultdict(list)
    for r in results:
        groups[{"en": "English", "sw": "Swahili", "mix": "Mixed"}[r.lang]].append(r)
    for r in results:
        groups[r.category].append(r)
    latencies = sorted(ms for r in results for ms in r.latencies_ms)
    lines = [
        f"# Receptionist evaluation: `{model}`",
        "",
        f"{len(results)} simulated conversations, run {datetime.now(UTC):%Y-%m-%d}.",
        "",
        "| Group | Runs | Passed | Incomplete | Wrong action | Error |",
        "|---|---|---|---|---|---|",
        row("**All**", results),
        *(row(name, rs) for name, rs in groups.items()),
        "",
    ]
    if latencies:
        p95 = latencies[min(len(latencies) - 1, int(len(latencies) * 0.95))]
        lines.append(
            f"- Reply time: median {statistics.median(latencies) / 1000:.1f}s, "
            f"95th percentile {p95 / 1000:.1f}s"
        )
    t_in, t_out = sum(r.input_tokens for r in results), sum(r.output_tokens for r in results)
    lines.append(f"- Receptionist tokens: {t_in:,} in, {t_out:,} out")
    if prices:
        cost = (t_in * prices[0] + t_out * prices[1]) / 1e6 / len(results)
        lines.append(f"- Cost per conversation: ${cost:.4f} (at ${prices[0]}/${prices[1]} per M)")
    if failures := [r for r in results if r.outcome != "pass"]:
        lines += ["", "## Not passed", ""]
        lines += [f"- `{r.id}` ({r.lang}): {r.outcome}, {r.detail}" for r in failures]
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description="Score the AI receptionist")
    ap.add_argument("--model", default=get_settings().receptionist_model)
    ap.add_argument("--patient-model", default="claude-sonnet-5-6")
    ap.add_argument("--only", help="scenario id or category")
    ap.add_argument("--lang", choices=list(LANGS))
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--price-in", type=float)
    ap.add_argument("--price-out", type=float)
    ap.add_argument("--show", action="store_true", help="print transcripts")
    ap.add_argument("--out", type=Path, default=Path("evals/results"))
    args = ap.parse_args()

    key = get_settings().anthropic_api_key
    if not key:
        ap.error("set ANTHROPIC_API_KEY first")
    scenarios = [
        s
        for s in load_scenarios()
        if (not args.only or args.only in (s.id, s.category))
        and (not args.lang or args.lang == s.lang)
    ]
    if not scenarios:
        ap.error("no scenario matches")
    receptionist, patient = ClaudeLLM(key, args.model), ClaudeLLM(key, args.patient_model)
    with ThreadPoolExecutor(args.workers) as pool:
        results = list(pool.map(lambda s: run_scenario(s, receptionist, patient), scenarios))

    if args.show:
        for r in results:
            print(f"\n=== {r.id} ({r.lang}): {r.outcome} {r.detail}", *r.transcript, sep="\n")
    prices = None
    if args.price_in is not None and args.price_out is not None:
        prices = (args.price_in, args.price_out)
    text = report(results, args.model, prices)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "report.md").write_text(text, encoding="utf-8")
    dump: list[dict[str, Any]] = [asdict(r) for r in results]
    (args.out / "runs.json").write_text(
        json.dumps(dump, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print("\n" + text)


if __name__ == "__main__":
    main()
