import os
import unittest
from types import SimpleNamespace
from unittest.mock import PropertyMock, patch

for name in (
    "LIVEKIT_URL",
    "LIVEKIT_API_KEY",
    "LIVEKIT_API_SECRET",
    "PR011_UPSTASH_VECTOR_REST_URL",
    "PR011_UPSTASH_VECTOR_REST_TOKEN",
):
    os.environ.setdefault(name, "test-only")

from agent import (  # noqa: E402
    DelegationAudioGate,
    GPTLiveAssistant,
    GPT_LIVE_BACKEND_ADDENDUM,
    _is_terminal_farewell,
    _sip_caller_number,
    variant,
)
from livekit import rtc  # noqa: E402
from livekit.agents import Agent  # noqa: E402


class AgentRuntimeTests(unittest.TestCase):
    def test_responses_delegation_has_faq_tool_and_safety_instructions(self) -> None:
        assistant = GPTLiveAssistant()
        self.assertEqual("responses", variant["delegation"])
        self.assertEqual("gpt-5.4-mini", variant["backend_model"])
        self.assertEqual(["search_pr011_faq"], [tool.info.name for tool in assistant.tools])
        self.assertIn("do not call any tool", GPT_LIVE_BACKEND_ADDENDUM)
        self.assertIn("Vector similarity alone does not establish relevance", GPT_LIVE_BACKEND_ADDENDUM)
        self.assertIn("najbliższą całodobową lecznicą weterynaryjną", assistant.instructions)

    def test_runtime_values_are_inside_context(self) -> None:
        assistant = GPTLiveAssistant("+48123456789")
        instructions = assistant.instructions
        context = instructions.split("# Context\n", 1)[1].split("# Capabilities", 1)[0]
        self.assertEqual(1, instructions.count("# Context\n"))
        self.assertIn("- Current date and time in Poland:", context)
        self.assertIn("- Tomorrow in Poland:", context)
        self.assertIn("- Day after tomorrow in Poland:", context)
        self.assertIn("- Lead's phone number: +48123456789", context)

    def test_runtime_date_is_recomputed_for_each_session(self) -> None:
        with patch(
            "agent.runtime_calendar_context",
            side_effect=["- Current date and time in Poland: first", "- Current date and time in Poland: second"],
        ):
            first = GPTLiveAssistant().instructions
            second = GPTLiveAssistant().instructions
        self.assertIn("Current date and time in Poland: first", first)
        self.assertIn("Current date and time in Poland: second", second)

    def test_urgent_veterinary_instructions_and_confirmed_closed_status(self) -> None:
        instructions = GPTLiveAssistant(clinic_status="closed").instructions
        urgent_section = instructions.split("## Safety priority: urgent veterinary situations", 1)[1].split("## 1. Greeting", 1)[0]
        self.assertIn("Tatravet status at call start, based on approved opening hours: closed", instructions)
        self.assertIn("najbliższą całodobową lecznicą weterynaryjną", urgent_section)
        self.assertIn("Never claim that you will transfer the call, alert a doctor", urgent_section)
        self.assertIn("Recepcja oddzwoni jak tylko będzie mogła. Do widzenia.", urgent_section)
        self.assertIn("do not collect callback details", urgent_section)
        self.assertNotIn("sto dwanaście", instructions)

    def test_urgent_callback_farewell_closes_the_session(self) -> None:
        self.assertTrue(_is_terminal_farewell(
            "Proszę skontaktować się z lecznicą. Recepcja oddzwoni jak tylko będzie mogła. Do widzenia."
        ))
        self.assertTrue(_is_terminal_farewell("Dziękujemy za kontakt z Tatravet. Do widzenia."))
        self.assertFalse(_is_terminal_farewell("Recepcja oddzwoni jak tylko będzie mogła."))

    def test_sip_number_uses_validated_attribute_or_identity(self) -> None:
        sip_kind = rtc.ParticipantKind.PARTICIPANT_KIND_SIP
        self.assertEqual(
            "+48123456789",
            _sip_caller_number(
                SimpleNamespace(
                    kind=sip_kind,
                    identity="sip_+48123456789",
                    attributes={"sip.phoneNumber": "invalid"},
                )
            ),
        )
        self.assertIsNone(
            _sip_caller_number(
                SimpleNamespace(
                    kind=rtc.ParticipantKind.PARTICIPANT_KIND_STANDARD,
                    identity="sip_+48123456789",
                    attributes={},
                )
            )
        )


class DelegationAudioGateTests(unittest.TestCase):
    def test_delegation_clears_queued_voice_audio(self) -> None:
        assistant = GPTLiveAssistant()
        with patch.object(Agent, "session", new_callable=PropertyMock) as session:
            assistant._on_server_event({
                "type": "session.delegation.created",
                "delegation": {"id": "faq-1", "target": "responses"},
            })
        session.return_value.output.audio.clear_buffer.assert_called_once()

    def test_mutes_through_faq_tool_and_releases_after_backend_answer(self) -> None:
        gate = DelegationAudioGate()
        self.assertTrue(gate.on_server_event({
            "type": "session.delegation.created",
            "delegation": {"id": "faq-1", "target": "responses"},
        }))
        self.assertTrue(gate.active)
        gate.on_server_event({
            "type": "response.event", "delegation_id": "faq-1",
            "event": {"type": "response.created"},
        })
        gate.on_server_event({
            "type": "response.event", "delegation_id": "faq-1",
            "event": {"type": "response.output_item.done", "item": {
                "type": "function_call", "status": "completed",
            }},
        })
        gate.on_server_event({
            "type": "response.event", "delegation_id": "faq-1",
            "event": {"type": "response.completed"},
        })
        self.assertTrue(gate.active)
        gate.on_server_event({
            "type": "response.event", "delegation_id": "faq-1",
            "event": {"type": "response.created"},
        })
        gate.on_server_event({
            "type": "response.event", "delegation_id": "faq-1",
            "event": {"type": "response.completed"},
        })
        self.assertFalse(gate.active)

    def test_failed_delegation_and_new_caller_turn_release_gate(self) -> None:
        gate = DelegationAudioGate()
        gate.on_server_event({"type": "session.delegation.created", "delegation": {
            "id": "faq-1", "target": "responses",
        }})
        gate.on_server_event({
            "type": "response.event", "delegation_id": "faq-1",
            "event": {"type": "response.failed"},
        })
        self.assertFalse(gate.active)
        gate.on_server_event({"type": "session.delegation.created", "delegation": {
            "id": "faq-2", "target": "responses",
        }})
        gate.on_caller_speech_started()
        self.assertFalse(gate.active)


class DelegationAudioOutputTests(unittest.IsolatedAsyncioTestCase):
    async def test_filler_message_is_dropped_but_later_answer_passes(self) -> None:
        assistant = GPTLiveAssistant()

        async def frames(*values):
            for value in values:
                yield value

        assistant._audio_gate.on_server_event({
            "type": "session.delegation.created",
            "delegation": {"id": "faq-1", "target": "responses"},
        })
        filler = [frame async for frame in assistant.realtime_audio_output_node(
            frames("filler-audio"), None
        )]
        self.assertEqual([], filler)
        assistant._audio_gate.on_server_event({
            "type": "response.event", "delegation_id": "faq-1",
            "event": {"type": "response.completed"},
        })
        answer = [frame async for frame in assistant.realtime_audio_output_node(
            frames("answer-audio"), None
        )]
        self.assertEqual(["answer-audio"], answer)

    async def test_partial_filler_does_not_resume_after_backend_finishes(self) -> None:
        assistant = GPTLiveAssistant()

        async def frames():
            yield "already-started"
            assistant._audio_gate.on_server_event({
                "type": "session.delegation.created",
                "delegation": {"id": "faq-1", "target": "responses"},
            })
            yield "filler-during-lookup"
            assistant._audio_gate.on_server_event({
                "type": "response.event", "delegation_id": "faq-1",
                "event": {"type": "response.completed"},
            })
            yield "old-filler-tail"

        spoken = [frame async for frame in assistant.realtime_audio_output_node(frames(), None)]
        self.assertEqual(["already-started"], spoken)


if __name__ == "__main__":
    unittest.main()
