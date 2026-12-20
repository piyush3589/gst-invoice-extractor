import json
import os

DEFAULT_MODEL = "gemini-3.5-flash-lite"


class GeminiLLM:
    def __init__(self, api_key=None, model=None):
        from google import genai
        from google.genai import types
        self.types = types
        self.client = genai.Client(
            api_key=api_key or os.environ["GEMINI_API_KEY"],
            http_options=types.HttpOptions(timeout=60_000,
                                           retry_options=types.HttpRetryOptions(attempts=4)))
        self.model = model or os.getenv("GEMINI_MODEL", DEFAULT_MODEL)

    def __call__(self, system, user):
        cfg = self.types.GenerateContentConfig(system_instruction=system,
                                               response_mime_type="application/json", temperature=0)
        return self.client.models.generate_content(model=self.model, contents=user, config=cfg).text or ""


def parse_json(text):
    start, end = text.find("{"), text.rfind("}")
    try:
        value = json.loads(text[start:end + 1])
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}
