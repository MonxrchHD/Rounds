from types import SimpleNamespace

from rounds.tutor import SYSTEM_PROMPT_PATH, generate_reply


class FakeClient:
    def __init__(self):
        self.calls = []
        self.messages = SimpleNamespace(create=self.create)

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(
            content=[SimpleNamespace(type="text", text="Reply")],
            usage=SimpleNamespace(input_tokens=1, output_tokens=1),
        )


def test_generate_reply_uses_given_system_prompt():
    client = FakeClient()
    generate_reply("Answer", [], [], client, system_prompt="TEST PROMPT")
    assert client.calls[0]["system"] == "TEST PROMPT"


def test_generate_reply_defaults_to_tutor_system_file():
    client = FakeClient()
    generate_reply("Answer", [], [], client)
    assert client.calls[0]["system"] == SYSTEM_PROMPT_PATH.read_text(encoding="utf-8")
