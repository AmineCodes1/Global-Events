"""Tests for recording and trimming API samples."""

from __future__ import annotations

import csv
import io

from scripts import record_samples


def test_firms_world_trims_rows_and_keeps_header(monkeypatch):
    class Response:
        text = "latitude,longitude,frp\n1,2,3\n4,5,6\n7,8,9\n"

        @staticmethod
        def raise_for_status():
            return None

    monkeypatch.setenv("FIRMS_MAP_KEY", "sample-key")
    monkeypatch.setattr(
        record_samples.requests, "get", lambda *args, **kwargs: Response()
    )

    sample = record_samples.firms_world(max_rows=2)
    rows = list(csv.DictReader(io.StringIO(sample)))

    assert len(rows) == 2
    assert rows[-1]["latitude"] == "4"
