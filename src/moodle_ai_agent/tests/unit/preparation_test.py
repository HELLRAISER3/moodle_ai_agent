import pytest

import moodle_ai_agent.data_preparation.data_preparation as preparation


def test_parse_and_chunk_fails_when_parser_raises(monkeypatch, tmp_path):

    file_path = tmp_path / "corrupted.docx"
    file_path.touch()

    def failing_parser(path):
        raise RuntimeError("Document parsing failed")

    monkeypatch.setitem(
        preparation.PARSERS,
        ".docx",
        failing_parser,
    )

    with pytest.raises(RuntimeError, match="Document parsing failed"):
        preparation.parse_and_chunk(file_path)