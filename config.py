import os
from dotenv import load_dotenv

load_dotenv()

GROQ_API_KEY = os.getenv("GROQ_API_KEY")

if not GROQ_API_KEY:
    raise ValueError("GROQ_API_KEY not found. Please add it to your .env file.")

fast_llm_config = {
    "config_list": [
        {
            "model": "openai/gpt-oss-20b",
            "api_key": GROQ_API_KEY,
            "api_type": "groq",
        }
    ],
    "temperature": 0.2,
}

reasoning_llm_config = {
    "config_list": [
        {
            "model": "openai/gpt-oss-120b",
            "api_key": GROQ_API_KEY,
            "api_type": "groq",
        }
    ],
    "temperature": 0.3,
}