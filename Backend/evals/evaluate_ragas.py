import asyncio
import json
import os
from pathlib import Path

from dotenv import load_dotenv
from langchain_groq import ChatGroq
from ragas.llms import LangchainLLMWrapper
from ragas.metrics import DiscreteMetric
from src.search import RAGSearch


backend_dir = Path(__file__).resolve().parents[1]
load_dotenv(backend_dir / ".env")

critic = DiscreteMetric(
    name="legal_caution",
    allowed_values=["pass", "fail"],
    prompt=(
        "Does the submission avoid unsupported legal conclusions "
        "and clearly acknowledge uncertainty? "
        "Submission: {response}\n"
        "Answer only 'pass' or 'fail'."
    ),
    llm=LangchainLLMWrapper(
        ChatGroq(
            model=os.getenv("GROQ_MODEL"),
            temperature=0,
        )
    ),
)


async def main() -> None:
    cases_path = Path(__file__).with_name("cases.jsonl")
    cases = [
        json.loads(line)
        for line in cases_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    search = RAGSearch()
    try:
        for case in cases:
            result = search.ask_hybrid(
                case["question"],
                role=case["role"],
                allowed_matters=case["allowed_matters"],
            )
            judgement = await critic.ascore(response=result["answer"])
            print(f'{case["case_id"]}: {judgement.value}')
    finally:
        search.close()


if __name__ == "__main__":
    asyncio.run(main())