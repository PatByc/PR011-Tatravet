import asyncio
import json
import logging
import os
import re
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv
from livekit import agents, rtc
from livekit.agents import (
    Agent,
    AgentServer,
    AgentSession,
    ChatContext,
    ChatMessage,
    ConversationItemAddedEvent,
    inference,
    room_io,
)

from livekit_upstash_faq import query_pr011_faq
from livekit_eocr import deliver_session_report, reporting_configured
from opening_hours import NO_CONFIRMED_HOURS, current_clinic_status_from_text, opening_hours_answer
from temporal_context import (
    calendar_only_answer,
    faq_query_with_poland_date,
    is_opening_hours_question,
    poland_now,
    runtime_calendar_context,
)

load_dotenv(ROOT / ".env")

required_env = ("LIVEKIT_URL", "LIVEKIT_API_KEY", "LIVEKIT_API_SECRET")
missing_env = [name for name in required_env if not os.environ.get(name)]
if missing_env:
    raise RuntimeError(f"Missing required environment variables: {', '.join(missing_env)}")

logger = logging.getLogger("pr011-livekit-benchmark")
PROMPT_FILE = Path(__file__).with_name("prompt.md")
SETTINGS_FILE = Path(__file__).with_name("settings.json")
# GPT-Live context-channel appends are capped at 500 tokens; stay conservatively below it.
MAX_KNOWLEDGE_CHARS = 1_200


def _markdown_block(text: str, heading: str) -> str:
    marker = f"## {heading}"
    try:
        remainder = text.split(marker, 1)[1]
        fenced = remainder.split("```", 2)[1]
    except IndexError as exc:
        raise ValueError(f"Missing fenced block under '{marker}'") from exc
    return fenced.split("\n", 1)[1].rsplit("\n", 1)[0].strip()


def _format_knowledge(results: list[dict]) -> str:
    facts: list[str] = []
    used = 0
    for result in results:
        data = result.get("data")
        if not isinstance(data, str) or not data.strip():
            continue
        remaining = MAX_KNOWLEDGE_CHARS - used
        if remaining <= 0:
            break
        # Upstash data starts with internal Category/Question labels. Commentary is
        # speech-oriented, so pass only the approved answer body to GPT-Live.
        fact = data.strip().split("\n\n", 1)[-1][:remaining]
        facts.append(fact)
        used += len(fact)

    if not facts:
        return (
            "Nie mam potwierdzonej informacji. Najlepiej sprawdzić to bezpośrednio "
            "z personelem Tatravet."
        )

    return "\n\n".join(facts)


def _grounded_answer(question: str, results: list[dict]) -> tuple[str, str]:
    if is_opening_hours_question(question):
        answer = opening_hours_answer(question, results)
        return answer, "missing" if answer == NO_CONFIRMED_HOURS else "ok"
    return _format_knowledge(results), "ok" if results else "missing"


prompt = PROMPT_FILE.read_text(encoding="utf-8")
SHARED_PROMPT = _markdown_block(prompt, "System Prompt")
APPROVED_FACTS = SHARED_PROMPT.split("<approved_tatravet_facts>", 1)[1].split(
    "</approved_tatravet_facts>", 1
)[0]
GPT_LIVE_ADDENDUM = _markdown_block(prompt, "GPT-Live Addendum")
GPT_LIVE_BACKEND_ADDENDUM = _markdown_block(prompt, "GPT-Live Backend Addendum")
CASCADE_ADDENDUM = _markdown_block(prompt, "Cascaded RAG Addendum")
FIRST_MESSAGE = _markdown_block(prompt, "First Message")


def _first_message_for_now(now: datetime | None = None) -> str:
    local_hour = poland_now(now).hour
    greeting = "Dzień dobry" if 6 <= local_hour < 18 else "Dobry wieczór"
    return FIRST_MESSAGE.format(greeting=greeting)


def _inject_runtime_context(template: str, caller_number: str | None, clinic_status: str) -> str:
    marker = "# Context\n"
    if template.count(marker) != 1:
        raise ValueError("Expected one Context heading in the prompt")
    phone_context = caller_number or "unavailable in call metadata"
    return template.replace(
        marker,
        f"{marker}{runtime_calendar_context()}\n"
        f"- Tatravet status at call start, based on approved opening hours: {clinic_status}.\n"
        f"- Lead's phone number: {phone_context}\n",
        1,
    )


def _session_instructions(addendum: str, caller_number: str | None = None, clinic_status: str = "unknown") -> str:
    shared = _inject_runtime_context(SHARED_PROMPT, caller_number, clinic_status)
    return f"{shared}\n\n{addendum}"


def _sip_caller_number(participant) -> str | None:
    if participant.kind != rtc.ParticipantKind.PARTICIPANT_KIND_SIP:
        return None
    identity = participant.identity
    candidates = (
        participant.attributes.get("sip.phoneNumber"),
        identity[4:] if identity.startswith("sip_") else None,
    )
    for value in candidates:
        if isinstance(value, str) and re.fullmatch(r"\+[1-9]\d{7,14}", value):
            return value
    return None

settings = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
config = settings["livekit"]
variant_name = os.environ.get("PR011_LIVEKIT_VARIANT", config["default_variant"])
try:
    variant = config["variants"][variant_name]
except KeyError as exc:
    available = ", ".join(sorted(config["variants"]))
    raise RuntimeError(
        f"Unknown PR011_LIVEKIT_VARIANT '{variant_name}'. Available: {available}"
    ) from exc

if variant["pipeline"] == "gpt-live-client":
    # GPT-Live handles turn detection and this session has no local VAD.
    # Skip preloading unused local inference weights in the job forkserver.
    os.environ.setdefault("LIVEKIT_AGENTS_PRELOAD_LOCAL_INFERENCE", "0")

if variant["pipeline"] == "cascade-rag":
    missing_knowledge_env = [
        name for name in ("PR011_UPSTASH_VECTOR_REST_URL", "PR011_UPSTASH_VECTOR_REST_TOKEN")
        if not os.environ.get(name)
    ]
    if missing_knowledge_env:
        raise RuntimeError(f"Missing required environment variables: {', '.join(missing_knowledge_env)}")


class GPTLiveAssistant(Agent):
    def __init__(self, caller_number: str | None = None, clinic_status: str = "unknown") -> None:
        super().__init__(
            instructions=_session_instructions(GPT_LIVE_ADDENDUM, caller_number, clinic_status),
            tools=[],
        )

    async def on_enter(self) -> None:
        @self.duplex_session.on("delegation_created")
        def log_delegation(event) -> None:
            # Keep transcripts, delegation IDs, and caller details out of logs.
            logger.info("GPT-Live delegation created: mode=%s source=%s", event.mode, event.source)


class CascadedRAGAssistant(Agent):
    def __init__(self, caller_number: str | None = None) -> None:
        super().__init__(
            instructions=_session_instructions(CASCADE_ADDENDUM, caller_number)
        )

    async def on_user_turn_completed(
        self,
        turn_ctx: ChatContext,
        new_message: ChatMessage,
    ) -> None:
        started = time.perf_counter()
        try:
            question = new_message.text_content
            if (calendar_answer := calendar_only_answer(question)) is not None:
                knowledge, status = calendar_answer, "calendar"
            else:
                results = await query_pr011_faq(
                    faq_query_with_poland_date(question)
                )
                knowledge, status = _grounded_answer(question, results)
        except Exception:
            logger.exception("PR011 cascaded RAG lookup failed")
            knowledge = _format_knowledge([])
            status = "error"

        duration_ms = round((time.perf_counter() - started) * 1000)
        logger.info(
            "PR011 pre-generation RAG resolved",
            extra={
                "benchmark_variant": variant_name,
                "knowledge_status": status,
                "knowledge_duration_ms": duration_ms,
            },
        )
        turn_ctx.add_message(role="assistant", content=knowledge)


def _is_terminal_farewell(text: str) -> bool:
    normalized = " ".join(re.sub(r"[^\w\s]", " ", text.casefold()).split())
    return normalized.endswith("do widzenia")


server = AgentServer(num_idle_processes=1)
_sip_sessions: dict[str, dict[str, object]] = {}


async def on_session_end(ctx: agents.JobContext) -> None:
    report = ctx.make_session_report()
    try:
        report_dir = ROOT / ".tmp" / "livekit-session-reports"
        report_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        room_name = "".join(
            character if character.isalnum() or character in "-_" else "_"
            for character in ctx.room.name
        )
        path = report_dir / f"{timestamp}_{variant_name}_{room_name}.json"
        payload = {
            "benchmark_variant": variant_name,
            "report": report.to_dict(),
        }
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        logger.info("Saved PR011 session report locally")
    except Exception:
        logger.warning("Could not save local PR011 session report")
    sip = _sip_sessions.pop(ctx.job.id, {})
    try:
        await deliver_session_report(
            report, caller=sip.get("caller"), is_sip=bool(sip.get("is_sip")),
            agent_name=config["agent_name"],
        )
    except Exception:
        logger.error("PR011 LiveKit end-of-call delivery failed")


def _gpt_live_model(backend_instructions: str) -> inference.DuplexModel:
    return inference.DuplexModel(
        model=variant["model"],
        voice=variant["voice"],
        extra_kwargs={
            "delegation": variant["delegation"],
            "responses_options": {
                "model": variant["backend_model"],
                "instructions": backend_instructions,
                "parallel_tool_calls": False,
            },
        },
    )


@server.rtc_session(agent_name=config["agent_name"], on_session_end=on_session_end)
async def entrypoint(ctx: agents.JobContext):
    sip = {"is_sip": False, "caller": None}
    _sip_sessions[ctx.job.id] = sip

    def capture_sip(participant) -> None:
        if participant.kind != rtc.ParticipantKind.PARTICIPANT_KIND_SIP:
            return
        sip["is_sip"] = True
        sip["caller"] = _sip_caller_number(participant) or sip["caller"]

    @ctx.room.on("participant_connected")
    def on_participant_connected(participant) -> None:
        capture_sip(participant)

    @ctx.room.on("participant_attributes_changed")
    def on_participant_attributes_changed(_changed, participant) -> None:
        capture_sip(participant)

    if not reporting_configured():
        logger.warning("PR011 end-of-call integration is not configured")
    await ctx.connect()
    for participant in ctx.room.remote_participants.values():
        capture_sip(participant)
    if not ctx.room.remote_participants:
        try:
            capture_sip(await asyncio.wait_for(ctx.wait_for_participant(), timeout=2))
        except TimeoutError:
            pass

    caller_number = sip["caller"] if isinstance(sip["caller"], str) else None
    pipeline = variant["pipeline"]
    if pipeline == "gpt-live-client":
        clinic_status = current_clinic_status_from_text(APPROVED_FACTS)
        backend_instructions = _inject_runtime_context(
            GPT_LIVE_BACKEND_ADDENDUM, caller_number, clinic_status
        )
        session = AgentSession(llm=_gpt_live_model(backend_instructions))
        assistant: Agent = GPTLiveAssistant(caller_number, clinic_status)
    elif pipeline == "cascade-rag":
        session = AgentSession(
            stt=inference.STT(
                model=variant["stt_model"],
                language=variant["language"],
            ),
            llm=inference.LLM(model=variant["llm_model"]),
            tts=inference.TTS(
                model=variant["tts_model"],
                voice=variant["voice"],
                language=variant["language"],
            ),
        )
        assistant = CascadedRAGAssistant(caller_number)
    else:
        raise RuntimeError(f"Unsupported PR011 LiveKit pipeline: {pipeline}")

    @session.on("conversation_item_added")
    def close_after_farewell(event: ConversationItemAddedEvent) -> None:
        item = event.item
        if not isinstance(item, ChatMessage) or item.role != "assistant":
            return
        if _is_terminal_farewell(item.text_content):
            logger.info("Farewell committed; draining audio and closing session")
            session.shutdown(drain=True)

    logger.info("Starting PR011 LiveKit benchmark variant: %s", variant_name)
    await session.start(
        room=ctx.room,
        agent=assistant,
        room_options=room_io.RoomOptions(delete_room_on_close=True),
    )
    await session.generate_reply(instructions=f"Say exactly in Polish: {_first_message_for_now()}")


if __name__ == "__main__":
    agents.cli.run_app(server)
