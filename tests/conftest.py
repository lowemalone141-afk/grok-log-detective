import pytest


class FakeClient:
    """Stands in for GrokClient: returns queued replies and records prompts."""

    def __init__(self, *replies: str) -> None:
        self.replies = list(replies)
        self.calls: list[list[dict[str, str]]] = []

    def chat(self, messages, temperature=0.2):
        self.calls.append([dict(m) for m in messages])
        if not self.replies:
            raise AssertionError("FakeClient ran out of replies")
        return self.replies.pop(0)


@pytest.fixture
def fake():
    return FakeClient
