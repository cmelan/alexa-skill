"""Nova AI: bilingual Alexa custom skill, backed by the OpenAI Responses API."""
import json
import os
import urllib.error
import urllib.request

MODEL = os.getenv("OPENAI_MODEL", "gpt-6-luna")
API_URL = "https://api.openai.com/v1/responses"
MAX_HISTORY = 6

STRINGS = {
    "en": {
        "welcome": "Hello, I'm Nova. What would you like to ask?",
        "help": "Say ask, followed by any question. Say start a new conversation to clear our chat.",
        "reprompt": "What else would you like to ask?",
        "clear": "I've cleared our conversation. What's your next question?",
        "bye": "Goodbye!",
        "missing": "I didn't catch your question. Say ask, followed by your question.",
        "error": "I couldn't connect to my AI service right now. Please try again.",
        "setup": "Nova's AI service isn't configured yet. Please finish the backend setup.",
    },
    "de": {
        "welcome": "Hallo, ich bin Nova. Was möchtest du fragen?",
        "help": "Sage frage und dann deine Frage. Sage neues Gespräch, um unseren Chat zurückzusetzen.",
        "reprompt": "Was möchtest du noch fragen?",
        "clear": "Ich habe unser Gespräch zurückgesetzt. Was ist deine nächste Frage?",
        "bye": "Bis bald!",
        "missing": "Ich habe deine Frage nicht verstanden. Sage frage und danach deine Frage.",
        "error": "Mein KI-Dienst ist gerade nicht erreichbar. Bitte versuche es noch einmal.",
        "setup": "Novas KI-Dienst ist noch nicht eingerichtet. Bitte schließe die Einrichtung ab.",
    },
}


def response(text, strings, history=None, end=False):
    result = {
        "version": "1.0",
        "sessionAttributes": {"history": history or []},
        "response": {"outputSpeech": {"type": "PlainText", "text": text},
                     "shouldEndSession": end},
    }
    if not end:
        result["response"]["reprompt"] = {
            "outputSpeech": {"type": "PlainText", "text": strings["reprompt"]}
        }
        result["response"]["card"] = {"type": "Simple", "title": "Nova AI", "content": text}
    return result


def clean_history(value):
    if not isinstance(value, list):
        return []
    return [{"role": item["role"], "content": item["content"][:1200]}
            for item in value[-MAX_HISTORY:]
            if isinstance(item, dict) and item.get("role") in ("user", "assistant")
            and isinstance(item.get("content"), str)]


def ask_ai(question, history, language):
    key = os.environ.get("OPENAI_API_KEY", "")
    if not key:
        raise ValueError("OPENAI_API_KEY is missing")
    language_name = "German" if language == "de" else "English"
    payload = {
        "model": os.getenv("OPENAI_MODEL", MODEL),
        "instructions": ("You are Nova, a helpful personal voice assistant. "
                         "Answer clearly and briefly in plain spoken language, usually within 2 or 3 sentences. "
                         "Do not use Markdown. Do not claim to control devices or access information you cannot access. "
                         f"Reply in {language_name}. If the user clearly asks in the other supported language, use that language."),
        "input": history + [{"role": "user", "content": question}],
        "reasoning": {"effort": "none"},
        "max_output_tokens": 240,
        "store": False,
    }
    request = urllib.request.Request(API_URL, data=json.dumps(payload).encode("utf-8"),
                                     headers={"Authorization": f"Bearer {key}",
                                              "Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(request, timeout=5.5) as conn:
        data = json.load(conn)
    answer = " ".join(part.get("text", "")
                      for item in data.get("output", []) if item.get("type") == "message"
                      for part in item.get("content", []) if part.get("type") == "output_text").strip()
    if not answer:
        raise RuntimeError("Empty response from AI")
    return answer[:2000]


def lambda_handler(event, context):
    req = event.get("request", {})
    session = event.get("session", {}) or {}
    locale = req.get("locale", "en-GB")
    language = "de" if locale.startswith("de") else "en"
    strings = STRINGS[language]
    actual_skill = (event.get("context", {}).get("System", {}).get("application", {}).get("applicationId")
                    or session.get("application", {}).get("applicationId"))
    expected_skill = os.environ.get("ALEXA_SKILL_ID")
    if not expected_skill or actual_skill != expected_skill:
        # Fail closed; do not make an API call for an unrecognised skill.
        return response(strings["setup"], strings, end=True)
    history = clean_history(session.get("attributes", {}).get("history", []))
    request_type = req.get("type")
    if request_type == "SessionEndedRequest":
        return {"version": "1.0", "response": {"shouldEndSession": True}}
    if request_type == "LaunchRequest":
        return response(strings["welcome"], strings, history)
    if request_type != "IntentRequest":
        return response(strings["missing"], strings, history)
    intent = req.get("intent", {})
    name = intent.get("name")
    if name in ("AMAZON.StopIntent", "AMAZON.CancelIntent", "AMAZON.NavigateHomeIntent"):
        return response(strings["bye"], strings, end=True)
    if name == "AMAZON.HelpIntent":
        return response(strings["help"], strings, history)
    if name == "ClearConversationIntent":
        return response(strings["clear"], strings)
    if name != "AskIntent":
        return response(strings["missing"], strings, history)
    question = str(intent.get("slots", {}).get("question", {}).get("value", "")).strip()[:1200]
    if not question:
        return response(strings["missing"], strings, history)
    if not os.environ.get("OPENAI_API_KEY"):
        return response(strings["setup"], strings, history)
    try:
        reply = ask_ai(question, history, language)
    except (OSError, ValueError, RuntimeError) as error:
        # Do not log questions, history, keys, or the provider's error body.
        print("AI request failed:", type(error).__name__, getattr(error, "code", ""))
        return response(strings["error"], strings, history)
    updated = (history + [{"role": "user", "content": question},
                          {"role": "assistant", "content": reply}])[-MAX_HISTORY:]
    return response(reply, strings, updated)
