import asyncio
import json
import os
import unittest
from unittest.mock import AsyncMock, patch

import httpx

from app.resume_llm import (
    ResumeExtractionError,
    _groq_endpoint,
    extract_resume_profile,
    merge_profile_lists,
    normalize_profile,
)


class ResumeLlmTests(unittest.TestCase):
    def test_groq_endpoint_normalizes_base_and_chat_urls(self):
        expected = "https://api.groq.com/openai/v1/chat/completions"
        self.assertEqual(_groq_endpoint("https://api.groq.com/openai/v1/"), expected)
        self.assertEqual(_groq_endpoint("https://api.groq.com/openai/v1/chat/"), expected)
        self.assertEqual(_groq_endpoint(expected + "/"), expected)

    def test_normalize_profile_discards_invalid_email_and_deduplicates_lists(self):
        profile = normalize_profile({
            "name": "  Asha Rao ",
            "email": "not-an-email",
            "city": "Bengaluru, India",
            "goal_role": "Seeking a product management role.",
            "education": ["B.Tech, Indian Institute of Technology Bombay, 2022", "IIT Bombay", 4],
            "unknown": "ignored",
        })

        self.assertEqual(profile["name"], "Asha Rao")
        self.assertEqual(profile["email"], "")
        self.assertEqual(profile["city"], "Bengaluru")
        self.assertEqual(profile["goal_role"], "product management")
        self.assertEqual(profile["education"], ["IIT Bombay"])
        self.assertEqual(profile["skills"], [])

    def test_merge_adds_rule_found_facts_without_duplicate_college_aliases(self):
        profile = normalize_profile({"education": ["Indian Institute of Technology Bombay"]})
        fallback = {
            "name": "",
            "email": "",
            "city": "",
            "goal_role": "",
            "education": ["IIT Bombay"],
            "companies": ["Example Corp"],
            "skills": [],
            "interests": [],
        }

        result = merge_profile_lists(profile, fallback)

        self.assertEqual(result["education"], ["IIT Bombay"])
        self.assertEqual(result["companies"], ["Example Corp"])

    def test_groq_requires_explicit_external_data_consent(self):
        with patch("app.resume_llm.httpx.AsyncClient.post", new_callable=AsyncMock) as post:
            with self.assertRaises(ResumeExtractionError):
                asyncio.run(extract_resume_profile("private resume text", "groq"))
        post.assert_not_awaited()

    def test_local_ollama_response_is_parsed(self):
        content = json.dumps({
            "name": "Asha Rao",
            "email": "asha@example.com",
            "city": "Bengaluru",
            "goal_role": "Product Manager",
            "education": ["IIT Bombay"],
            "companies": ["Example Labs"],
            "skills": ["Python"],
            "interests": ["fintech"],
        })
        request = httpx.Request("POST", "http://127.0.0.1:11434/api/chat")
        response = httpx.Response(200, json={"message": {"content": content}}, request=request)

        with patch("app.resume_llm.httpx.AsyncClient.post", new_callable=AsyncMock) as post:
            post.return_value = response
            with patch.dict(os.environ, {
                "OLLAMA_URL": "http://127.0.0.1:11434/api/chat",
                "OLLAMA_MODEL": "llama3.2:latest",
            }, clear=True):
                result = asyncio.run(extract_resume_profile("resume text", "ollama"))

        self.assertEqual(result["name"], "Asha Rao")
        self.assertEqual(result["education"], ["IIT Bombay"])
        self.assertEqual(post.await_args.args[0], "http://127.0.0.1:11434/api/chat")
        self.assertEqual(post.await_args.kwargs["json"]["model"], "llama3.2:latest")
        self.assertEqual(post.await_args.kwargs["json"]["options"]["num_ctx"], 2048)
        self.assertEqual(post.await_args.kwargs["json"]["keep_alive"], "10m")
        self.assertEqual(post.await_args.kwargs["json"]["format"]["type"], "object")

    def test_groq_requires_key_before_network_request(self):
        with patch.dict(os.environ, {}, clear=True):
            with patch("app.resume_llm.httpx.AsyncClient.post", new_callable=AsyncMock) as post:
                with self.assertRaises(ResumeExtractionError):
                    asyncio.run(extract_resume_profile("private resume text", "groq", allow_external=True))
        post.assert_not_awaited()

    def test_groq_uses_cloud_only_after_consent_and_key_are_present(self):
        content = json.dumps({"name": "Asha Rao"})
        request = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
        response = httpx.Response(
            200,
            json={"choices": [{"message": {"content": content}}]},
            request=request,
        )

        with patch.dict(os.environ, {
            "GROQ_API_KEY": "test-key",
            "GROQ_API_URL": "https://api.groq.com/openai/v1/",
        }, clear=True):
            with patch("app.resume_llm.httpx.AsyncClient.post", new_callable=AsyncMock) as post:
                post.return_value = response
                result = asyncio.run(
                    extract_resume_profile("resume text", "groq", allow_external=True)
                )

        self.assertEqual(result["name"], "Asha Rao")
        self.assertEqual(post.await_args.kwargs["headers"]["Authorization"], "Bearer test-key")
        self.assertEqual(
            post.await_args.args[0],
            "https://api.groq.com/openai/v1/chat/completions",
        )


if __name__ == "__main__":
    unittest.main()
