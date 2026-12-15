"""The bulk submissions request must not ask Canvas to group its answer."""

from __future__ import annotations

from canvas_export.canvas_api.rest_client import CanvasClient


def test_bulk_course_submissions_is_not_grouped(monkeypatch):
    # Canvas goes by whether `grouped` is there, not by its value: "false" too has it
    # nest each student's submissions, and the exporter then finds none.
    asked: dict = {}

    def get_paginated(self, url, *, params=None):
        asked.update(url=url, params=params or {})
        # As Canvas answers.
        record = {"id": 1, "user_id": 7, "assignment": {"id": 3}}
        if "grouped" in asked["params"]:
            yield {"user_id": 7, "section_id": 1, "submissions": [record]}
        else:
            yield record

    monkeypatch.setattr(CanvasClient, "get_paginated", get_paginated)
    client = CanvasClient("https://canvas.example.com", "token")

    records = list(client.bulk_course_submissions(42))

    assert asked["url"] == "courses/42/students/submissions"
    assert "grouped" not in asked["params"]
    assert [r["assignment"]["id"] for r in records] == [3]
