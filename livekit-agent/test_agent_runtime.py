import asyncio
import hashlib
import os
import unittest
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import PropertyMock, patch

for name in (
    "LIVEKIT_URL",
    "LIVEKIT_API_KEY",
    "LIVEKIT_API_SECRET",
):
    os.environ.setdefault(name, "test-only")

from agent import (  # noqa: E402
    APPROVED_FACTS,
    GPTLiveAssistant,
    GPT_LIVE_BACKEND_ADDENDUM,
    _first_message_for_now,
    _gpt_live_model,
    _inject_runtime_context,
    _is_terminal_farewell,
    _sip_caller_number,
    variant,
)
from livekit import rtc  # noqa: E402
from opening_hours import current_clinic_status_from_text  # noqa: E402


class AgentRuntimeTests(unittest.TestCase):
    def test_duplex_model_uses_backend_without_faq_recovery(self) -> None:
        with patch("agent.inference.DuplexModel") as model_factory:
            _gpt_live_model("backend instructions")
        options = model_factory.call_args.kwargs["extra_kwargs"]
        self.assertNotIn("delegation_recovery", options)
        self.assertEqual("responses", options["delegation"])
        self.assertEqual("gpt-5.4-mini", options["responses_options"]["model"])

    def test_delegation_log_omits_transcript_and_ids(self) -> None:
        callbacks = {}

        class FakeDuplexSession:
            def on(self, name):
                def register(callback):
                    callbacks[name] = callback
                    return callback
                return register

        assistant = GPTLiveAssistant()
        with patch.object(GPTLiveAssistant, "duplex_session", new_callable=PropertyMock) as duplex:
            duplex.return_value = FakeDuplexSession()
            asyncio.run(assistant.on_enter())
        with self.assertLogs("pr011-livekit-benchmark", level="INFO") as captured:
            callbacks["delegation_created"](SimpleNamespace(
                mode="responses", source="manual", id="private-id",
                pending_transcript="private-transcript",
            ))
        self.assertIn("mode=responses source=manual", captured.output[0])
        self.assertNotIn("private-id", captured.output[0])
        self.assertNotIn("private-transcript", captured.output[0])

    def test_approved_facts_are_injected_without_faq_tool(self) -> None:
        assistant = GPTLiveAssistant()
        self.assertEqual("responses", variant["delegation"])
        self.assertEqual("gpt-5.4-mini", variant["backend_model"])
        self.assertEqual([], assistant.tools)
        self.assertEqual("prompt-injected-v4", variant["knowledge"])
        self.assertEqual(
            "7f9d8228b266937bf16c4c102b9559daf856f457a433142df0bbaafc935fd1b1",
            hashlib.sha256(APPROVED_FACTS.encode()).hexdigest(),
        )
        self.assertIn("Tatravet nie wykonuje badania echo serca", assistant.instructions)
        self.assertIn("Raz w miesiącu istnieje możliwość konsultacji kardiologicznej", assistant.instructions)
        self.assertIn("16 godzin na czczo", assistant.instructions)
        self.assertIn("12 godzin na czczo", assistant.instructions)
        self.assertIn("Clinic-specific factual questions are answered directly", GPT_LIVE_BACKEND_ADDENDUM)
        backend = _inject_runtime_context(GPT_LIVE_BACKEND_ADDENDUM, None, "unknown")
        self.assertNotIn("<approved_tatravet_facts>", backend)
        self.assertIn("- Current date and time in Poland:", backend)
        self.assertIn("najbliższą całodobową lecznicą weterynaryjną", assistant.instructions)
        self.assertEqual(
            "open",
            current_clinic_status_from_text(APPROVED_FACTS, datetime(2026, 12, 1, 10, 0, tzinfo=UTC)),
        )
        self.assertEqual(
            "unknown",
            current_clinic_status_from_text(APPROVED_FACTS, datetime(2026, 12, 24, 10, 0, tzinfo=UTC)),
        )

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

    def test_greeting_uses_warsaw_hour_at_morning_and_evening_boundaries(self) -> None:
        cases = (
            (datetime(2026, 11, 29, 4, 59, tzinfo=UTC), "Dobry wieczór"),
            (datetime(2026, 11, 29, 5, 0, tzinfo=UTC), "Dzień dobry"),
            (datetime(2026, 11, 29, 16, 59, tzinfo=UTC), "Dzień dobry"),
            (datetime(2026, 11, 29, 17, 0, tzinfo=UTC), "Dobry wieczór"),
        )
        for instant, greeting in cases:
            with self.subTest(instant=instant):
                message = _first_message_for_now(instant)
                self.assertTrue(message.startswith(f"{greeting}, tutaj recepcja Tatravet"))
                self.assertEqual(1, message.count("W czym mogę pomóc?"))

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
        self.assertTrue(_is_terminal_farewell(
            "Proszę skontaktować się z lecznicą. Recepcja oddzwoni, jak tylko będzie mogła. Do widzenia."
        ))
        self.assertTrue(_is_terminal_farewell("Dziękujemy za kontakt z Tatravet. Do widzenia."))
        self.assertTrue(_is_terminal_farewell("Tatravet dziękuje za rozmowę. Do widzenia."))
        self.assertFalse(_is_terminal_farewell("Recepcja oddzwoni jak tylko będzie mogła."))
        self.assertFalse(_is_terminal_farewell("Czy mogę jeszcze w czymś pomóc?"))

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


if __name__ == "__main__":
    unittest.main()
