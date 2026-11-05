from moodle_ai_agent.pipelines.data_preparation_pipeline import batch_preparation, prepare_file

from pathlib import Path

import pytest


def test_prepare_file():
    test_pptx = Path("tests/fixtures/test_course_dir/test1.pptx")
    test_html = Path("tests/fixtures/test_course_dir/test2.html")
    test_docx = Path("tests/fixtures/test_course_dir/test3.docx")
    test_pdf = Path("tests/fixtures/test_course_dir/test4.pdf")
    test_txt = Path("tests/fixtures/test_course_dir/test5.txt")

    with pytest.raises(ValueError):
        prepare_file(test_txt)
    

def test_batch_preparation():
    sample_test_course_dir = Path("tests/fixtures/test_course_dir")
