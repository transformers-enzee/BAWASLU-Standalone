"""Server-owned public fixtures for the isolated AI6 pilot.

No free text, history, uploaded files, profile data, or client-supplied
clearance can reach the external research provider via this contract.
"""
PROMPTS = {
    "general": "Explain the difference between weather and climate.",
    "oversight": "What are the general principles of impartial election observation?",
    "current": "What is the latest publicly announced guidance from BAWASLU Indonesia? Cite original official publications and dates.",
    "creative": "Write a short poem about the sea.",
}


def list_prompts():
    return [{"id": key, "question": question} for key, question in PROMPTS.items()]


def select_prompt(body):
    if not isinstance(body, dict) or set(body) != {"prompt_id"}:
        raise ValueError("Only a server-approved public prompt_id is accepted")
    prompt_id = body["prompt_id"]
    if not isinstance(prompt_id, str) or prompt_id not in PROMPTS:
        raise ValueError("Unknown public pilot prompt")
    return PROMPTS[prompt_id]
