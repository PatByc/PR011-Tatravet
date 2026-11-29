import os
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, PropertyMock, patch

for name in (
    "LIVEKIT_URL",
    "LIVEKIT_API_KEY",
    "LIVEKIT_API_SECRET",
    "PR011_UPSTASH_VECTOR_REST_URL",
    "PR011_UPSTASH_VECTOR_REST_TOKEN",
):
    os.environ.setdefault(name, "test-only")

from agent import (  # noqa: E402
    GPTLiveAssistant,
    _client_delegation_result,
    _is_terminal_farewell,
    _sip_caller_number,
    variant,
)
from livekit import rtc  # noqa: E402
from livekit.agents import Agent  # noqa: E402


class AgentRuntimeTests(unittest.TestCase):
    def test_client_delegation_uses_gpt_live_without_a_backend_model(self) -> None:
        assistant = GPTLiveAssistant()
        self.assertEqual("client", variant["delegation"])
        self.assertNotIn("backend_model", variant)
        self.assertEqual([], assistant.tools)
        self.assertIn("vector similarity alone does not establish relevance", assistant.instructions)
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


class ClientDelegationTests(unittest.IsolatedAsyncioTestCase):
    async def test_client_result_is_returned_to_gpt_live_and_pending_state_clears(self) -> None:
        assistant = GPTLiveAssistant()
        delegation = SimpleNamespace(id="synthetic-delegation", pending_transcript="Czy wykonujecie USG?")
        assistant._pending_delegations.add(delegation.id)
        with patch(
            "agent._client_delegation_result",
            new=AsyncMock(return_value=("Tak, wykonujemy USG.", "Speak the approved answer.", "ok")),
        ), patch.object(Agent, "duplex_session", new_callable=PropertyMock) as duplex:
            await assistant._resolve_delegation(delegation)
        duplex.return_value.append_instructions.assert_called_once_with(
            "Speak the approved answer.", delegation_id=delegation.id
        )
        duplex.return_value.append_commentary.assert_called_once_with(
            "Tak, wykonujemy USG.", delegation_id=delegation.id
        )
        self.assertFalse(assistant._pending_delegations)

    async def test_possible_emergency_skips_faq_and_returns_safety_decision_to_gpt_live(self) -> None:
        with patch("agent.query_pr011_faq", new_callable=AsyncMock) as lookup:
            commentary, instruction, status = await _client_delegation_result(
                "Mój pies nie może oddychać. Czy jesteście otwarci?"
            )
        lookup.assert_not_awaited()
        self.assertEqual("possible_emergency", status)
        self.assertIn("urgent veterinary safety policy", instruction)
        self.assertNotIn("godzin", commentary)

    async def test_hours_use_only_approved_matching_faq(self) -> None:
        unrelated = {"metadata": {"source": "KB_PR011_Tatravet_v2.md"}, "data": "Badania krwi\n\nOdpowiedź o badaniach."}
        with patch("agent.query_pr011_faq", new_callable=AsyncMock, return_value=[unrelated]) as lookup:
            commentary, _, status = await _client_delegation_result("W jakich godzinach pracujecie w sobotę?")
        lookup.assert_awaited_once()
        self.assertEqual("missing", status)
        self.assertEqual("Nie mam potwierdzonych godzin otwarcia na ten dzień. Najlepiej sprawdzić to bezpośrednio z personelem Tatravet.", commentary)

    async def test_only_approved_faq_entries_reach_gpt_live(self) -> None:
        results = [
            {"metadata": {"source": "unapproved"}, "data": "Czy wykonujecie USG?\n\nNie."},
            {"metadata": {"source": "KB_PR011_Tatravet_v2.md"}, "data": "Czy wykonujecie USG?\n\nTak, wykonujemy USG."},
        ]
        with patch("agent.query_pr011_faq", new_callable=AsyncMock, return_value=results):
            commentary, instruction, status = await _client_delegation_result("Czy wykonujecie USG?")
        self.assertEqual("retrieved", status)
        self.assertIn("Tak, wykonujemy USG.", commentary)
        self.assertNotIn("Odpowiedź: Nie.", commentary)
        self.assertIn("directly answers", instruction)


if __name__ == "__main__":
    unittest.main()
