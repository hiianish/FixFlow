from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from langchain_core.callbacks import CallbackManagerForRetrieverRun
from langchain_core.documents import Document
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.retrievers import BaseRetriever
from langchain_text_splitters import MarkdownHeaderTextSplitter
from pydantic import ConfigDict, Field
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.pipeline import FeatureUnion

from .config import Settings
from .llm import StructuredChain, build_chat_model
from .schemas import RAGAnswer

FALLBACK_ANSWER = (
    "I'm sorry, I don't have that information with me. I'll pass this question to a "
    "human colleague who will call you back with the correct details."
)

@dataclass
class KBChunk:
    chunk_id: str
    title: str
    kind: str
    answer: str
    text: str
    rows: list[dict[str, str]] = field(default_factory=list)

def load_chunks(path: Path) -> list[KBChunk]:
    markdown = Path(path).read_text(encoding="utf-8")
    splitter = MarkdownHeaderTextSplitter(headers_to_split_on=[("##", "section")], strip_headers=False)
    docs = splitter.split_text(markdown)
    chunks: list[KBChunk] = []
    for doc in docs:
        section = (doc.metadata.get("section") or "").strip()
        lines = doc.page_content.strip().splitlines()
        if lines and lines[0].startswith("## "):
            lines = lines[1:]
        body = "\n".join(lines).strip()
        if section.startswith("FAQ-"):
            chunk_id, _, title = section.partition("·")
            chunk_id = chunk_id.strip()
            title = title.strip()
            answer = re.sub(r"^\*\*Answer:\*\*\s*", "", body, flags=re.I).strip()
            chunks.append(KBChunk(chunk_id=chunk_id, title=title, kind="faq", answer=answer, text=f"{title}\n{answer}"))
        elif section.lower().startswith("price list"):
            title = section.partition("·")[2].strip() or "Standard fixed-fee services"
            rows: list[dict[str, str]] = []
            for line in body.splitlines():
                line = line.strip()
                if not line.startswith("|"):
                    continue
                cells = [c.strip() for c in line.strip("|").split("|")]
                if len(cells) < 2 or set(cells[0]) <= {"-", " ", ":"} or cells[0].lower() == "service":
                    continue
                rows.append({"service": cells[0], "price": cells[1]})
            chunks.append(KBChunk(chunk_id="PRICE-LIST", title=title, kind="price_list", answer="", text=f"{title}\n{body}", rows=rows))
    if not chunks:
        raise ValueError(f"No chunks loaded from {path}")
    return chunks

class TfidfRetriever(BaseRetriever):

    model_config = ConfigDict(arbitrary_types_allowed=True)

    vectorizer: Any
    matrix: Any
    chunks: list[Any]
    k: int = 3

    def _get_relevant_documents(
        self, query: str, *, run_manager: CallbackManagerForRetrieverRun | None = None
    ) -> list[Document]:
        query_vec = self.vectorizer.transform([query])
        sims = cosine_similarity(query_vec, self.matrix).ravel()
        order = sims.argsort()[::-1][: self.k]
        docs: list[Document] = []
        for index in order:
            chunk: KBChunk = self.chunks[int(index)]
            docs.append(
                Document(
                    page_content=chunk.text,
                    metadata={
                        "chunk_id": chunk.chunk_id,
                        "title": chunk.title,
                        "kind": chunk.kind,
                        "score": round(float(sims[index]), 4),
                    },
                )
            )
        return docs

RAG_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You are the knowledge assistant for FixFlow HomeCare, a home appliance service company.\n"
            "Answer the customer's question using ONLY the retrieved context below.\n"
            "Rules:\n"
            "1. If the context directly answers the question, reply briefly (under 40 words), set grounded=true and list the chunk ids you used.\n"
            "2. If the context does not directly answer it, set grounded=false and answer exactly: 'I'm sorry, I don't have that information with me. I'll pass this question to a human colleague who will call you back with the correct details.'\n"
            "3. Never guess prices. The price list only covers fixed-fee general services. Questions about the cost of a specific repair, a diagnosis or a final bill are NOT answered by the context - set grounded=false for those.\n\n"
            "Retrieved context:\n{context}",
        ),
        ("human", "{question}"),
    ]
)

_STOPWORDS = set(
    "a an the is are am was were be been being do does did i my me we our you your it its this that these those of to "
    "for in on at by with and or but if then so can could will would should shall may might must have has had please tell "
    "about what which who whom how much many when where why yes no from as not".split()
)
_PRICE_WORDS = ("cost", "price", "charge", "fee", "rate", "kitna", "kitne", "paisa", "paise", "rupees", "rs", "inr", "₹", "kharch", "खर्च", "कितन")

def content_words(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9\u0900-\u097F]+", text.lower())
    result: set[str] = set()
    for word in words:
        if word in _STOPWORDS or len(word) <= 1:
            continue
        if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
            word = word[:-1]
        result.add(word)
    return result

def looks_like_repair_cost_question(question: str) -> bool:
    low = question.lower()
    has_cost = any(w in low for w in _PRICE_WORDS) or "how much" in low
    has_repair = any(w in low for w in ("repair", "fix", "fault", "defect", "मरम्मत", "ठीक", "theek"))
    return has_cost and has_repair

class RAGService:
    def __init__(self, faq_path: Path, settings: Settings, model=None):
        self.settings = settings
        self.chunks = load_chunks(faq_path)
        self._by_id = {c.chunk_id: c for c in self.chunks}

        self.vectorizer = FeatureUnion(
            [
                ("word", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, lowercase=True)),
                ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True, lowercase=True)),
            ]
        )
        corpus = [f"{c.title}\n{c.text}" for c in self.chunks]
        self.matrix = self.vectorizer.fit_transform(corpus)
        self.retriever = TfidfRetriever(
            vectorizer=self.vectorizer, matrix=self.matrix, chunks=self.chunks, k=3
        )

        if model is None and settings.use_real_llm:
            model = build_chat_model(settings)
        self.chain = StructuredChain(
            name="rag.answer",
            prompt=RAG_PROMPT,
            schema=RAGAnswer,
            mock_fn=self._mock_answer,
            settings=settings,
            model=model,
        )

    def answer(self, question: str) -> tuple[RAGAnswer, dict[str, Any]]:
        docs = self.retriever.invoke(question)
        retrieved = [
            {
                "chunk_id": d.metadata["chunk_id"],
                "title": d.metadata["title"],
                "score": d.metadata["score"],
            }
            for d in docs
        ]
        context = "\n\n".join(
            f"[{d.metadata['chunk_id']}] {d.metadata['title']}\n{d.page_content}" for d in docs
        )
        result, meta = self.chain.invoke({"question": question, "context": context, "docs": docs})

        if result.grounded and looks_like_repair_cost_question(question):
            result = RAGAnswer(
                answer=FALLBACK_ANSWER,
                grounded=False,
                used_chunk_ids=[],
                confidence=0.0,
                handoff_reason=f'No entry in the FAQ or price list gives the final cost; "{question}" needs a human estimate.',
            )
        if not result.grounded and not result.handoff_reason:
            result = result.model_copy(
                update={"handoff_reason": f'No FAQ or price-list entry directly answers: "{question}"'}
            )

        debug = {
            "question": question,
            "retrieved": retrieved,
            "provider": meta["provider"],
            "prompt": meta["prompt"],
            "fallback_used": meta["fallback_used"],
            "error": meta["error"],
        }
        return result, debug

    def _ungrounded(self, question: str) -> RAGAnswer:
        return RAGAnswer(
            answer=FALLBACK_ANSWER,
            grounded=False,
            used_chunk_ids=[],
            confidence=0.0,
            handoff_reason=f'No FAQ or price-list entry directly answers: "{question}"',
        )

    def _mock_answer(self, prompt_vars: dict[str, Any]) -> RAGAnswer:
        question: str = prompt_vars["question"]
        docs: list[Document] = prompt_vars.get("docs", [])
        q_low = question.lower()

        if looks_like_repair_cost_question(question):
            return self._ungrounded(question)

        q_words = content_words(question)

        for doc in docs:
            if doc.metadata.get("kind") != "faq":
                continue
            title_words = content_words(doc.metadata["title"])
            if not title_words:
                continue
            overlap = q_words & title_words
            coverage = len(overlap) / len(title_words)
            if coverage >= 0.6 and len(overlap) >= 1:
                chunk = self._by_id[doc.metadata["chunk_id"]]
                return RAGAnswer(
                    answer=chunk.answer,
                    grounded=True,
                    used_chunk_ids=[chunk.chunk_id],
                    confidence=round(min(0.99, 0.6 + float(doc.metadata["score"])), 2),
                )

        row = self._match_price_row(question) if self._has_price_intent(q_low) else None
        if row is not None:
            return RAGAnswer(
                answer=(
                    f"Yes — {row['service']} is a fixed-fee standard service priced at ₹{row['price']} "
                    "(labour only; spare parts are extra)."
                ),
                grounded=True,
                used_chunk_ids=["PRICE-LIST"],
                confidence=0.9,
            )

        return self._ungrounded(question)

    @staticmethod
    def _has_price_intent(q_low: str) -> bool:
        return "how much" in q_low or any(re.search(re.escape(w) + r"\b", q_low) for w in _PRICE_WORDS)

    def _match_price_row(self, question: str) -> dict[str, str] | None:
        low = question.lower()
        price_chunk = self._by_id.get("PRICE-LIST")
        if not price_chunk:
            return None

        def row_starting(prefix: str) -> dict[str, str] | None:
            for row in price_chunk.rows:
                if row["service"].lower().startswith(prefix):
                    return row
            return None

        if any(w in low for w in ("visiting", "visit fee", "inspection")) and any(
            w in low for w in ("fee", "charge", "cost", "price", "kitna")
        ):
            return row_starting("visiting")

        service_words = any(w in low for w in ("service", "clean", "cleaning"))
        if not service_words:
            return None
        appliance_rows = [
            ("ac", r"\b(ac|a\.?c\.?)\b|air[\s-]*conditioner"),
            ("washing machine", r"washing[\s-]*machine|\bwasher\b"),
            ("refrigerator", r"refrigerator|\bfridge\b"),
            ("microwave", r"microwave"),
            ("chimney", r"chimney"),
        ]
        for prefix, pattern in appliance_rows:
            if re.search(pattern, low):
                return row_starting(prefix)
        return None
