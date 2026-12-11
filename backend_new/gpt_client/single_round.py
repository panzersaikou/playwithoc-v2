from gpt_client.llm_client import call_single_text


def call_single_round(system_prompt: str, user_prompt: str) -> str:
    """Use the same configured provider as the story workspace."""
    return call_single_text(system_prompt, user_prompt)
