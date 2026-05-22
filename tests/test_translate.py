from __future__ import annotations

from codex_shim.translate import chat_completion_to_response, responses_to_anthropic, responses_to_chat


def test_responses_to_chat_text_input():
    # instructions と text input を持つ Responses request が，system/user messages を持つ chat request へ変換されることを確認する．
    body = {"model": "slug", "instructions": "System", "input": "Hello", "stream": True, "max_output_tokens": 99}
    out = responses_to_chat(body, "real-model")
    assert out["model"] == "real-model"
    assert out["stream"] is True
    assert out["max_tokens"] == 99
    assert out["messages"] == [{"role": "system", "content": "System"}, {"role": "user", "content": "Hello"}]


def test_responses_function_tools_convert_to_chat_shape():
    # Responses API の function tool 定義が，Chat Completions API の function tool 形状へ変換されることを確認する．
    body = {
        "model": "slug",
        "input": "Hi",
        "tools": [{"type": "function", "name": "do_work", "description": "Do work", "parameters": {"type": "object"}}],
    }
    out = responses_to_chat(body, "real-model")
    assert out["tools"] == [
        {
            "type": "function",
            "function": {"name": "do_work", "description": "Do work", "parameters": {"type": "object"}},
        }
    ]


def test_responses_to_anthropic_messages():
    # Responses API の message input が，Anthropic Messages API の messages と max_tokens へ変換されることを確認する．
    body = {"model": "slug", "input": [{"role": "user", "content": [{"type": "input_text", "text": "Hi"}]}]}
    out = responses_to_anthropic(body, "claude-real", 123)
    assert out["model"] == "claude-real"
    assert out["max_tokens"] == 123
    assert out["messages"] == [{"role": "user", "content": "Hi"}]


def test_chat_completion_to_response_strips_think():
    # upstream が返した `<think>` block を取り除いて，Codex が読む Responses 形式の本文だけを返すことを確認する．
    payload = {
        "id": "chatcmpl_1",
        "choices": [{"message": {"role": "assistant", "content": "<think>secret</think>Hello"}}],
    }
    out = chat_completion_to_response(payload, "slug")
    assert out["model"] == "slug"
    assert out["output"][0]["content"][0]["text"] == "Hello"
