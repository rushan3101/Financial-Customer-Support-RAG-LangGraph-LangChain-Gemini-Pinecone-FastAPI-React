"""Evaluation pipeline comparing retrieval stages and optional end-to-end answer quality.

Usage:
    python -m app.evaluation.evaluate --validate-only
    python -m app.evaluation.evaluate
    python -m app.evaluation.evaluate --include-generation --output evaluation_results.json
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import sys
import time
from pathlib import Path
from typing import Any

BACKEND_ROOT = Path(__file__).resolve().parent.parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.config import ALLOWED_SOURCE_FILES, get_settings
from app.schemas.chat_schema import RAGResponse
from app.schemas.retrieval_schema import RetrievedChunk
from app.services.embeddings import create_embedding_service
from app.services.llm_service import GeminiLLMService, validate_and_resolve_sources
from app.services.retriever import PineconeRetrieverService, RerankerService, deduplicate_chunks

logger = logging.getLogger(__name__)

DEFAULT_DATASET_PATH = Path(__file__).resolve().parent / "test_questions.json"

REQUIRED_QUESTION_FIELDS = {
    "id",
    "question",
    "expected_answer",
    "expected_sources",
    "question_type",
    "difficulty",
}


def validate_dataset(dataset_path: Path = DEFAULT_DATASET_PATH) -> tuple[bool, list[str], list[dict[str, Any]]]:
    """Validate evaluation dataset JSON syntax, schema, unique IDs, filenames, and pages."""
    errors: list[str] = []
    if not dataset_path.exists():
        return False, [f"Dataset not found: {dataset_path}"], []

    try:
        data = json.loads(dataset_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return False, [f"Invalid JSON: {exc}"], []

    if not isinstance(data, list) or not data:
        return False, ["Dataset must be a non-empty JSON list."], []

    seen_ids: set[str] = set()
    allowed_files = set(ALLOWED_SOURCE_FILES)

    for idx, item in enumerate(data):
        if not isinstance(item, dict):
            errors.append(f"Item {idx} is not an object.")
            continue
        missing = REQUIRED_QUESTION_FIELDS - set(item.keys())
        if missing:
            errors.append(f"Item {idx} missing fields: {sorted(missing)}")
            continue

        qid = str(item["id"])
        if qid in seen_ids:
            errors.append(f"Duplicate question ID: {qid}")
        seen_ids.add(qid)

        if not str(item["question"]).strip():
            errors.append(f"{qid}: question is empty.")
        if not str(item["expected_answer"]).strip():
            errors.append(f"{qid}: expected_answer is empty.")

        sources = item["expected_sources"]
        if not isinstance(sources, list):
            errors.append(f"{qid}: expected_sources must be a list.")
            continue
        if item["question_type"] != "insufficient_evidence" and not sources:
            errors.append(f"{qid}: non-insufficient_evidence question has empty expected_sources.")

        for s in sources:
            doc = s.get("document", "")
            section = s.get("section", "")
            page = s.get("page")
            if doc not in allowed_files:
                errors.append(f"{qid}: unknown document '{doc}'.")
            if not str(section).strip():
                errors.append(f"{qid}: empty expected section.")
            if not isinstance(page, int) or page < 1:
                errors.append(f"{qid}: invalid page number {page!r}.")

    return len(errors) == 0, errors, data


def is_chunk_relevant(chunk: RetrievedChunk, expected_sources: list[dict[str, Any]]) -> bool:
    """Match a retrieved chunk against expected (document + section) labels strictly."""
    c_doc = str(chunk.metadata.get("source_file", "")).lower().strip()
    c_sec = str(chunk.metadata.get("section_title", "")).lower().strip()
    for src in expected_sources:
        exp_doc = str(src.get("document", "")).lower().strip()
        exp_sec = str(src.get("section", "")).lower().strip()
        if c_doc == exp_doc and (exp_sec in c_sec or c_sec in exp_sec):
            return True
    return False


def compute_retrieval_metrics(
    ranked_chunks: list[RetrievedChunk],
    expected_sources: list[dict[str, Any]],
) -> dict[str, float]:
    """Compute Recall@10, Hit Rate@8, Precision@8, and MRR for a single query."""
    if not expected_sources:
        return {}

    top10 = ranked_chunks[:10]
    top8 = ranked_chunks[:8]

    matched_expected_10: set[tuple[str, str]] = set()
    for c in top10:
        c_doc = str(c.metadata.get("source_file", "")).lower().strip()
        c_sec = str(c.metadata.get("section_title", "")).lower().strip()
        for src in expected_sources:
            exp_doc = str(src.get("document", "")).lower().strip()
            exp_sec = str(src.get("section", "")).lower().strip()
            if c_doc == exp_doc and (exp_sec in c_sec or c_sec in exp_sec):
                matched_expected_10.add((exp_doc, exp_sec))

    recall_at_10 = len(matched_expected_10) / len(expected_sources)
    relevant_in_8 = sum(1 for c in top8 if is_chunk_relevant(c, expected_sources))
    hit_rate_at_8 = 1.0 if relevant_in_8 > 0 else 0.0
    precision_at_8 = relevant_in_8 / 8.0

    mrr = 0.0
    for rank_idx, c in enumerate(ranked_chunks, start=1):
        if is_chunk_relevant(c, expected_sources):
            mrr = 1.0 / rank_idx
            break

    return {
        "recall_at_10": recall_at_10,
        "hit_rate_at_8": hit_rate_at_8,
        "precision_at_8": precision_at_8,
        "mrr": mrr,
    }


def _aggregate_metrics(rows: list[dict[str, float]]) -> dict[str, float]:
    if not rows:
        return {"recall_at_10": 0.0, "hit_rate_at_8": 0.0, "precision_at_8": 0.0, "mrr": 0.0}
    keys = ("recall_at_10", "hit_rate_at_8", "precision_at_8", "mrr")
    return {k: round(sum(r[k] for r in rows) / len(rows), 4) for k in keys}


def compute_citation_metrics(
    cited_sources: list[dict[str, Any]],
    expected_sources: list[dict[str, Any]],
) -> dict[str, float]:
    """Compute Recall, Hit Rate, Precision, and MRR on the LLM's final validated sources.

    Matches (document + section) pairs strictly, consistent with retrieval relevance matching.
    """
    if not expected_sources:
        return {}

    matched_expected: set[tuple[str, str]] = set()
    matched_cited = 0
    mrr = 0.0

    for rank_idx, c_src in enumerate(cited_sources, start=1):
        c_doc = str(c_src.get("source", "")).lower().strip()
        c_sec = str(c_src.get("section", "")).lower().strip()
        is_hit = False
        for e_src in expected_sources:
            e_doc = str(e_src.get("document", "")).lower().strip()
            e_sec = str(e_src.get("section", "")).lower().strip()
            if c_doc == e_doc and (e_sec in c_sec or c_sec in e_sec):
                matched_expected.add((e_doc, e_sec))
                is_hit = True
        if is_hit:
            matched_cited += 1
            if mrr == 0.0:
                mrr = 1.0 / rank_idx

    recall = len(matched_expected) / len(expected_sources)
    hit_rate = 1.0 if matched_expected else 0.0
    precision = matched_cited / len(cited_sources) if cited_sources else 0.0

    return {
        "recall": round(recall, 4),
        "hit_rate": hit_rate,
        "precision": round(precision, 4),
        "mrr": round(mrr, 4),
    }


def _aggregate_citation_metrics(rows: list[dict[str, float]]) -> dict[str, float]:
    if not rows:
        return {}
    keys = ("recall", "hit_rate", "precision", "mrr")
    return {k: round(sum(r[k] for r in rows) / len(rows), 4) for k in keys}


def _infer_eval_category(expected_sources: list[dict[str, Any]]) -> dict[str, str] | None:
    file_to_cat = {
        "sample_1.pdf": "fixed_deposits_wealth",
        "sample_2.pdf": "payments_upi",
        "sample_3.pdf": "credit_cards",
        "sample_4.pdf": "savings_accounts",
        "sample_5.pdf": "personal_loans",
        "sample_6.pdf": "kyc_security",
    }
    if not expected_sources:
        return None
    docs = {s.get("document") for s in expected_sources}
    if len(docs) == 1:
        doc = next(iter(docs))
        cat = file_to_cat.get(doc)
        if cat:
            return {"category": cat}
    return None


_RETRY_DELAY_RE = re.compile(r"retry(?: in| after)?\s*(\d+(?:\.\d+)?)\s*s", re.IGNORECASE)


def _extract_retry_delay_seconds(exc: Exception) -> float | None:
    """Extract server-suggested retry delay from Gemini/Google API errors if present."""
    match = _RETRY_DELAY_RE.search(str(exc))
    if match:
        try:
            return float(match.group(1))
        except ValueError:
            return None
    return None


def _is_retryable_llm_error(exc: Exception) -> bool:
    """Return True for transient rate-limit, timeout, or server errors."""
    text = f"{type(exc).__name__} {exc}".lower()
    retry_signals = (
        "429",
        "resource_exhausted",
        "rate limit",
        "quota",
        "503",
        "502",
        "500",
        "504",
        "unavailable",
        "deadline",
        "timeout",
        "timed out",
        "connection",
    )
    return any(signal in text for signal in retry_signals)


def _call_gemini_with_rate_limit_and_retry(
    llm_service: GeminiLLMService,
    *,
    question: str,
    context_chunks: list[RetrievedChunk],
    min_interval_seconds: float,
    last_call_ts: float,
    max_retries: int,
) -> tuple[RAGResponse, float]:
    """Call Gemini respecting a minimum interval between requests and retrying transient errors."""
    for attempt in range(max_retries + 1):
        elapsed = time.monotonic() - last_call_ts
        if last_call_ts > 0 and elapsed < min_interval_seconds:
            sleep_for = min_interval_seconds - elapsed
            logger.info("Rate limiting Gemini: sleeping %.1fs before next request...", sleep_for)
            time.sleep(sleep_for)

        call_ts = time.monotonic()
        try:
            response = llm_service.generate_grounded_answer(
                question=question,
                history=[],
                context_chunks=context_chunks,
            )
            return response, call_ts
        except Exception as exc:
            if attempt >= max_retries or not _is_retryable_llm_error(exc):
                raise
            suggested = _extract_retry_delay_seconds(exc)
            backoff = suggested + 2.0 if suggested is not None else min(90.0, 10.0 * (2**attempt))
            logger.warning(
                "Gemini request failed (attempt %d/%d): %s. Retrying in %.1fs...",
                attempt + 1,
                max_retries,
                exc,
                backoff,
            )
            time.sleep(backoff)
            last_call_ts = call_ts

    raise RuntimeError("Unreachable retry loop exit")


def _build_results_payload(
    *,
    dataset_path: Path,
    stage1_rows: list[dict[str, float]],
    stage2_rows: list[dict[str, float]],
    stage3_rows: list[dict[str, float]],
    citation_rows: list[dict[str, float]],
    details: list[dict[str, Any]],
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "dataset_path": str(dataset_path),
        "evaluated_questions": len(stage1_rows),
        "stages": {
            "semantic_only": _aggregate_metrics(stage1_rows),
            "semantic_plus_metadata": _aggregate_metrics(stage2_rows),
            "semantic_metadata_reranked": _aggregate_metrics(stage3_rows),
        },
        "details": details,
    }
    if citation_rows:
        payload["citation_evaluation"] = {
            "evaluated_questions": len(citation_rows),
            **_aggregate_citation_metrics(citation_rows),
        }
    return payload


def _save_results(output_path: Path | None, payload: dict[str, Any]) -> None:
    if not output_path:
        return
    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = output_path.with_suffix(output_path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(output_path)


def run_evaluation(
    *,
    dataset_path: Path = DEFAULT_DATASET_PATH,
    include_generation: bool = False,
    output_path: Path | None = None,
    requests_per_minute: float = 10.0,
    max_retries: int = 4,
    resume: bool = False,
) -> dict[str, Any]:
    """Run retrieval comparison across 3 stages and optional rate-limited generation checks."""
    valid, errors, dataset = validate_dataset(dataset_path)
    if not valid:
        raise ValueError(f"Dataset validation failed: {errors}")

    if requests_per_minute <= 0:
        raise ValueError("requests_per_minute must be > 0")

    settings = get_settings()
    missing_pc = settings.missing_pinecone_credentials()
    if missing_pc:
        raise EnvironmentError(
            f"Missing Pinecone credentials for evaluation: {', '.join(missing_pc)}. "
            "Configure backend/.env before running live retrieval evaluation."
        )
    if include_generation and settings.missing_llm_credentials():
        raise EnvironmentError(
            "Missing GOOGLE_API_KEY required for --include-generation evaluation."
        )

    emb_service = create_embedding_service(settings)
    reranker_service = RerankerService(
        model_name=settings.reranker_model,
        pinecone_api_key=settings.pinecone_api_key,
    )
    retriever = PineconeRetrieverService(
        settings=settings,
        embedding_service=emb_service,
        reranker_service=reranker_service,
    )
    llm_service = GeminiLLMService(settings=settings) if include_generation else None

    min_interval = 60.0 / requests_per_minute
    last_llm_call_ts = 0.0

    existing_by_id: dict[str, dict[str, Any]] = {}
    if resume and output_path and output_path.exists():
        try:
            prev = json.loads(output_path.read_text(encoding="utf-8"))
            for row in prev.get("details", []):
                if isinstance(row, dict) and row.get("id"):
                    existing_by_id[str(row["id"])] = row
            logger.info("Resuming from %s (%d existing result(s))", output_path, len(existing_by_id))
        except Exception as exc:
            logger.warning("Could not load existing results for resume (%s); starting fresh.", exc)

    stage1_rows: list[dict[str, float]] = []
    stage2_rows: list[dict[str, float]] = []
    stage3_rows: list[dict[str, float]] = []
    citation_rows: list[dict[str, float]] = []
    details: list[dict[str, Any]] = []

    for item in dataset:
        qid = str(item["id"])
        question = item["question"]
        expected_sources = item["expected_sources"]
        if not expected_sources:
            continue

        # Reuse already-completed entries when --resume is set.
        if qid in existing_by_id:
            cached = existing_by_id[qid]
            has_gen = (not include_generation) or ("generated_answer" in cached)
            if has_gen:
                stage1_rows.append(cached["semantic_only"])
                stage2_rows.append(cached["semantic_plus_metadata"])
                stage3_rows.append(cached["semantic_metadata_reranked"])
                if "citation_metrics" in cached and cached["citation_metrics"]:
                    citation_rows.append(cached["citation_metrics"])
                details.append(cached)
                continue

        sem_chunks = retriever.retrieve_semantic(question, top_k=settings.semantic_top_k)
        m1 = compute_retrieval_metrics(sem_chunks, expected_sources)
        stage1_rows.append(m1)

        meta_filter = _infer_eval_category(expected_sources)
        meta_chunks = (
            retriever.retrieve_with_metadata(
                question,
                metadata_filter=meta_filter,
                top_k=settings.metadata_top_k,
            )
            if meta_filter
            else []
        )
        combined = deduplicate_chunks(sem_chunks, meta_chunks)
        combined_sorted = sorted(combined, key=lambda c: c.score, reverse=True)
        m2 = compute_retrieval_metrics(combined_sorted, expected_sources)
        stage2_rows.append(m2)

        reranked = reranker_service.rerank(question, combined, top_k=settings.final_top_k)
        m3 = compute_retrieval_metrics(reranked, expected_sources)
        stage3_rows.append(m3)

        entry: dict[str, Any] = {
            "id": qid,
            "question": question,
            "question_type": item["question_type"],
            "semantic_only": m1,
            "semantic_plus_metadata": m2,
            "semantic_metadata_reranked": m3,
        }

        if llm_service is not None:
            try:
                rag_response, last_llm_call_ts = _call_gemini_with_rate_limit_and_retry(
                    llm_service,
                    question=question,
                    context_chunks=reranked,
                    min_interval_seconds=min_interval,
                    last_call_ts=last_llm_call_ts,
                    max_retries=max_retries,
                )
                sources = validate_and_resolve_sources(rag_response.source_chunk_ids, reranked)
                cited_dicts = [s.model_dump() for s in sources]
                c_metrics = compute_citation_metrics(cited_dicts, expected_sources)
                citation_rows.append(c_metrics)
                expected_docs = {s["document"] for s in expected_sources}
                cited_docs = {s.source for s in sources}
                entry["generated_answer"] = rag_response.answer.strip()
                entry["cited_sources"] = cited_dicts
                entry["source_doc_match"] = bool(expected_docs & cited_docs)
                entry["citation_metrics"] = c_metrics
            except Exception as exc:
                logger.error("Generation failed for %s after retries: %s", qid, exc)
                entry["generation_error"] = f"{type(exc).__name__}: {exc}"

        details.append(entry)
        # Save checkpoint after each question so progress is never lost on API failures.
        _save_results(
            output_path,
            _build_results_payload(
                dataset_path=dataset_path,
                stage1_rows=stage1_rows,
                stage2_rows=stage2_rows,
                stage3_rows=stage3_rows,
                citation_rows=citation_rows,
                details=details,
            ),
        )

    results = _build_results_payload(
        dataset_path=dataset_path,
        stage1_rows=stage1_rows,
        stage2_rows=stage2_rows,
        stage3_rows=stage3_rows,
        citation_rows=citation_rows,
        details=details,
    )
    _save_results(output_path, results)
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate FinBase RAG retrieval and answering.")
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET_PATH)
    parser.add_argument("--validate-only", action="store_true")
    parser.add_argument("--include-generation", action="store_true")
    parser.add_argument(
        "--requests-per-minute",
        type=float,
        default=10.0,
        help="Max Gemini API calls per minute when --include-generation is enabled (default: 10).",
    )
    parser.add_argument(
        "--max-retries",
        type=int,
        default=4,
        help="Max retries per question on transient Gemini 429/5xx/timeout errors (default: 4).",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Resume from an existing --output JSON file and skip already-evaluated questions.",
    )
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    )

    if args.validate_only:
        ok, errors, data = validate_dataset(args.dataset)
        if not ok:
            print("Dataset validation FAILED:")
            for err in errors:
                print(f"  - {err}")
            return 1
        counts: dict[str, int] = {}
        for item in data:
            docs = sorted({s["document"] for s in item["expected_sources"]}) or ["insufficient_evidence"]
            for d in docs:
                counts[d] = counts.get(d, 0) + 1
        print(f"Dataset valid: {len(data)} questions.")
        for k, v in sorted(counts.items()):
            print(f"  - {k}: {v}")
        return 0

    try:
        results = run_evaluation(
            dataset_path=args.dataset,
            include_generation=args.include_generation,
            output_path=args.output,
            requests_per_minute=args.requests_per_minute,
            max_retries=args.max_retries,
            resume=args.resume,
        )
    except Exception as exc:
        logger.error("Evaluation aborted: %s", exc)
        return 1

    print("\n=== FinBase Retrieval Evaluation Summary ===")
    print(f"Evaluated questions: {results['evaluated_questions']}")
    for stage_name, metrics in results["stages"].items():
        print(
            f"  {stage_name:28s} | R@10={metrics['recall_at_10']:.4f} | "
            f"HR@8={metrics['hit_rate_at_8']:.4f} | P@8={metrics['precision_at_8']:.4f} | "
            f"MRR={metrics['mrr']:.4f}"
        )
    if "citation_evaluation" in results:
        cm = results["citation_evaluation"]
        print("\n=== Final LLM Citation Evaluation (Validated Sources) ===")
        print(
            f"  questions={cm['evaluated_questions']} | "
            f"Recall={cm['recall']:.4f} | Hit Rate={cm['hit_rate']:.4f} | "
            f"Precision={cm['precision']:.4f} | MRR={cm['mrr']:.4f}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
