import os
# pyrefly: ignore [missing-import]
from dotenv import load_dotenv
# pyrefly: ignore [missing-import]
from langchain_ollama import ChatOllama

load_dotenv()



def initialise_llm() -> ChatOllama:
    return ChatOllama(
        model=os.getenv("OLLAMA_MODEL", "gemma4:31b-cloud"),
        temperature=float(os.getenv("OLLAMA_TEMPERATURE", "0")),
        base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"),
        format="json",
        num_predict=4096,
    )


llm = initialise_llm()