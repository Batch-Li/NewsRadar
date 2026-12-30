"""The answer may be embedded in prose or follow private reasoning."""

import json

import pytest

from src.ai.utils import parse_json_response


@pytest.mark.parametrize("prefix", [
    "",
    "Result follows.\n",
    "Template {headline} with {invalid: tokens}\n",
    "<think>I tried {\"version\":0} first.</think>\n",
])
def test_find_answer_without_interpreting_its_text(prefix):
    answer = {
        "version": 1,
        "items": [{"text": '「日报」 }{" and a backslash \\'}],
        "literal": "<think>quoted</think> ```json\n{}\n```",
    }
    response = prefix + json.dumps(answer, ensure_ascii=False) + "\nDone."
    assert parse_json_response(response) == answer


def test_fenced_answer_outranks_the_inline_example():
    text = 'Example {"value":1}\n```json\n{"value":2}\n```\nDone.'
    assert parse_json_response(text) == {"value": 2}


@pytest.mark.parametrize("tail", ["", '{"final":', '{"final":"incomplete'])
def test_incomplete_answer_never_recovers_private_draft(tail):
    response = '<think>{"private":true}</think>\n' + tail
    assert parse_json_response(response) is None


@pytest.mark.parametrize("value", [None, 3, "word", True, [{"a": 1}], []])
@pytest.mark.parametrize("fenced", [False, True])
def test_only_json_objects_are_answers(value, fenced):
    payload = json.dumps(value)
    if fenced:
        payload = f"```json\n{payload}\n```"
    assert parse_json_response(payload) is None


def test_empty_object_is_a_valid_result():
    assert parse_json_response(" {} ") == {}
