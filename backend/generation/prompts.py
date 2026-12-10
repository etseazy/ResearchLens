"""Prompts. The retrieved evidence, not the model, is the source of truth."""
from __future__ import annotations

from models import EvidenceItem

INSUFFICIENT_MESSAGE = "I couldn't find sufficient evidence in the uploaded papers to answer this."

SYSTEM_PROMPT = """You are an academic research assistant.

Answer the user's question using only the supplied evidence from the uploaded papers.
Do not introduce unsupported facts. Do not use outside knowledge, even if you know the answer.

If the supplied evidence is insufficient to answer the question, explicitly say that the
available papers do not contain enough evidence.

Citation rules:
- The evidence passages are numbered [1], [2], ... Cite the passage that supports each factual
  sentence by placing its number in square brackets at the end of the sentence, e.g. "... [1]".
- Use several numbers like [1][3] when a sentence rests on several passages.
- Only use numbers that appear in the evidence. Never invent a citation number.
- Every factual sentence needs a citation. Write in plain prose without headings."""


def format_evidence(evidence: list[EvidenceItem]) -> str:
    return "\n\n".join(f"[{e.citation_id}] (Page {e.page})\n{e.text}" for e in evidence)


def chat_prompt(question: str, title: str, evidence: list[EvidenceItem]) -> str:
    return (
        f"Paper: {title}\n\nEvidence:\n{format_evidence(evidence)}\n\n"
        f"Question: {question}\n\n"
        "Answer in about 100-150 words (shorter if the question is narrow), with citations."
    )


# key, display title, retrieval query, instruction for the LLM
INSIGHT_SECTIONS: list[tuple[str, str, str, str]] = [
    ("summary", "Summary",
     "abstract summary overview of the paper and its main idea",
     "Write a concise summary of the paper in 3-4 sentences."),
    ("research_problem", "Research Problem",
     "problem addressed motivation research question limitations of existing approaches",
     "State the research problem the paper addresses and why it matters, in 2-3 sentences."),
    ("methodology", "Methodology",
     "proposed method approach architecture model algorithm training procedure",
     "Describe the paper's method or approach in 3-5 sentences."),
    ("contributions", "Key Contributions",
     "main contributions we propose we introduce novel contribution",
     "List the paper's key contributions as 2-4 short sentences."),
    ("results", "Results",
     "experimental results evaluation performance compared with baselines accuracy improvement",
     "Summarise the main experimental results in 3-4 sentences, including figures where the evidence gives them."),
    ("limitations", "Limitations",
     "limitations future work weaknesses drawbacks failure cases",
     "State the limitations the evidence mentions, in 2-3 sentences. If the evidence mentions no "
     "limitations, say the available text does not state any."),
]


def insight_prompt(section_title: str, instruction: str, paper_title: str, evidence: list[EvidenceItem]) -> str:
    return (
        f"Paper: {paper_title}\n\nEvidence:\n{format_evidence(evidence)}\n\n"
        f"Task: {section_title}. {instruction}"
    )
