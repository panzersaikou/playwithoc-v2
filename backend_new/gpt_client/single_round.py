from gpt_client.llm_client import get_client

def call_single_round(system_prompt: str, user_prompt: str) -> str:
    """
    通用 GPT 单轮对话调用接口。

    参数：
        system_prompt: GPT 系统提示词，用于设定角色和上下文
        user_prompt: 用户输入内容

    返回：
        GPT 回复的文本
    """
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt}
    ]

    response = get_client().chat.completions.create(
        model="deepseek-chat",
        messages=messages,
        stream=False,
        timeout=60
    )

    return response.choices[0].message.content.strip()
