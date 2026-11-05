import pytest
from pathlib import Path
from langchain_core.documents import Document

from moodle_ai_agent.data_preparation.parsers.parse_docx import docx_to_documents
from moodle_ai_agent.data_preparation.parsers.parse_html import html_to_documents
from moodle_ai_agent.data_preparation.parsers.parse_pptx import pptx_to_documents

def test_docx_to_documents_parsing():
    sample_path = Path("tests/fixtures/test.docx")
    documents = docx_to_documents(sample_path)

    assert documents[0] is Document

