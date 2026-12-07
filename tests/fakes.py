"""Shared test doubles for external boundaries."""


class FakeProvider:
    """Observable provider boundary; it never performs network I/O."""

    def __init__(self, calls=None, answer="provider answer", failure=None):
        self.calls = [] if calls is None else calls
        self.answer = answer
        self.failure = failure

    def moderate(self, question):
        self.calls.append(("moderate", question))
        if self.failure:
            raise self.failure

    def complete(self, messages):
        self.calls.append(("complete", messages))
        return self.answer
