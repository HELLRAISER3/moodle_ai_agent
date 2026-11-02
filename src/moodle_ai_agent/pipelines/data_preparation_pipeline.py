import os 

from src.moodle_ai_agent.data_preparation.parse_html import parse_html_directory
from src.moodle_ai_agent.data_preparation.parse_docx import parse_docx_directory
from src.moodle_ai_agent.data_preparation.parse_pptx import parse_pptx_directory
from src.moodle_ai_agent.data_preparation.chunking import _
from src.moodle_ai_agent.data_preparation.transcribe_media



def main():
    