import pytest
from pydantic import BaseModel

from app.agents.json_utils import parse_json_response


class Response(BaseModel):
    value: int


@pytest.mark.parametrize(
    "text",
    [
        '{"value": 7}',
        '```json\n{"value": 7}\n```',
        'Here is the result: {"value": 7} as requested.',
    ],
)
def test_parse_json_response_accepts_common_wrappers(text):
    assert parse_json_response(text, Response) == Response(value=7)


def test_parse_json_response_rejects_invalid_json():
    with pytest.raises(ValueError, match="Invalid JSON response"):
        parse_json_response("not a json object", Response)
