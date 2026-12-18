import json
import os
from urllib.request import Request, urlopen

from demo_app.api import ServedAnswer

ANSWER_URL = "http://127.0.0.1:8000/demo/answer"


def fetch_answer(question: str, *, include_retrieval: bool = False) -> ServedAnswer:
    request = Request(
        os.getenv("DEMO_ANSWER_URL", ANSWER_URL),
        data=json.dumps({"question": question, "include_retrieval": include_retrieval}).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(request, timeout=5) as response:
        return ServedAnswer.model_validate_json(response.read())
