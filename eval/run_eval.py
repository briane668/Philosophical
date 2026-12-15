"""
eval/run_eval.py — RAG Evaluation Pipeline
============================================
自行實作三個核心 RAG 指標，不依賴第三方評測框架。

指標定義：
  Faithfulness     = 答案中有幾成的 claims 有原典段落支撐
                     （答案拆成 claims → 逐一問 GPT 能否在 context 找到依據）

  Answer Relevancy = 答案有多切題
                     （把答案反推成問題 → 與原問題做 embedding cosine 相似度）

  Context Recall   = 正確答案需要的資訊，搜到的 context 涵蓋了多少
                     （ground truth 拆成 sentences → 逐一問 GPT 能否在 context 找到）

用法：
  cd C:\\Proj_Share\\philosophy
  py -3 -m eval.run_eval
"""

import asyncio
import json
import os
import sys
from pathlib import Path
from datetime import datetime

import numpy as np

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv
load_dotenv(ROOT / "backend" / ".env")

from sentence_transformers import SentenceTransformer
from qdrant_client import QdrantClient
import openai

# ── 設定 ────────────────────────────────────────────────────────
QDRANT_URL   = os.getenv("QDRANT_URL",   "http://localhost:6333")
COLLECTION   = os.getenv("COLLECTION",   "philosophy")
EMBED_MODEL  = os.getenv("EMBED_MODEL",  "paraphrase-multilingual-MiniLM-L12-v2")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
TOP_K        = int(os.getenv("TOP_K", "5"))
OPENAI_KEY   = os.getenv("OPENAI_API_KEY")

RAG_SYSTEM_PROMPT = """你是一位哲學對話助手，專門解讀斯多葛哲學。
請根據以下提供的原典段落來回答問題，以流暢的繁體中文回答。
即使段落沒有直接點明該主題，也請從段落中的斯多葛思想推論、歸納出答案；不要放棄推理。
只有當段落內容與問題完全無關時，才說「根據現有的原典段落，我無法回答這個問題」。
回答結尾請附上引用的書卷。"""

TEST_PATH    = Path(__file__).parent / "test_questions.json"
RESULTS_PATH = Path(__file__).parent / "results.json"


# ════════════════════════════════════════════════════════════════
# Step 1 — RAG Pipeline
# ════════════════════════════════════════════════════════════════

async def rag_query(question: str, model, qdrant, oai) -> dict:
    vec     = model.encode(question).tolist()
    results = qdrant.query_points(collection_name=COLLECTION, query=vec, limit=TOP_K)
    hits    = results.points
    contexts = [h.payload["text"] for h in hits]

    context_block = "\n\n".join(
        f"[Book {h.payload.get('book')}]\n{h.payload['text']}" for h in hits
    )
    resp = await oai.chat.completions.create(
        model=OPENAI_MODEL,
        messages=[
            {"role": "system", "content": RAG_SYSTEM_PROMPT},
            {"role": "user",   "content": f"原典段落：\n{context_block}\n\n問題：{question}"},
        ],
        temperature=0.3,
    )
    return {"answer": resp.choices[0].message.content.strip(), "contexts": contexts}


async def collect_samples(questions, model, qdrant, oai):
    samples = []
    for i, q in enumerate(questions, 1):
        print(f"  [{i}/{len(questions)}] {q['question'][:60]}...")
        result = await rag_query(q["question"], model, qdrant, oai)
        samples.append({
            "question":     q["question"],
            "answer":       result["answer"],
            "contexts":     result["contexts"],
            "ground_truth": q["ground_truth"],
        })
    return samples


# ════════════════════════════════════════════════════════════════
# Step 2 — Faithfulness
# 答案拆成 claims → 每個 claim 問 GPT 能否在 contexts 裡找到依據
# score = 有支撐的 claims 數 / 總 claims 數
# ════════════════════════════════════════════════════════════════

async def score_faithfulness(sample: dict, oai) -> float:
    answer   = sample["answer"]
    context  = "\n\n".join(sample["contexts"])

    # 1. 把答案拆成 claims
    split_resp = await oai.chat.completions.create(
        model=OPENAI_MODEL,
        messages=[{
            "role": "user",
            "content": (
                "Break the following answer into independent factual claims. "
                "Return ONLY a JSON array of strings, each being one claim.\n\n"
                f"Answer:\n{answer}"
            )
        }],
        temperature=0,
        response_format={"type": "json_object"},
    )
    try:
        raw = json.loads(split_resp.choices[0].message.content)
        # handle {"claims": [...]} or {"statements": [...]} or plain list
        claims = next(
            (v for v in raw.values() if isinstance(v, list)), []
        )
    except Exception:
        return 0.0

    if not claims:
        return 0.0

    # 2. 逐一驗證
    supported = 0
    for claim in claims:
        verify_resp = await oai.chat.completions.create(
            model=OPENAI_MODEL,
            messages=[{
                "role": "user",
                "content": (
                    "Given the following context, can the claim be directly supported "
                    "by information in the context? Answer only YES or NO.\n\n"
                    f"Context:\n{context}\n\nClaim: {claim}"
                )
            }],
            temperature=0,
        )
        if "YES" in verify_resp.choices[0].message.content.upper():
            supported += 1

    return supported / len(claims)


# ════════════════════════════════════════════════════════════════
# Step 3 — Answer Relevancy
# 把答案反推成 N 個可能的問題 → 與原問題做 embedding cosine 相似度
# score = average cosine similarity
# ════════════════════════════════════════════════════════════════

async def score_answer_relevancy(sample: dict, model, oai) -> float:
    answer   = sample["answer"]
    question = sample["question"]

    # 從答案生成 3 個可能的問題
    gen_resp = await oai.chat.completions.create(
        model=OPENAI_MODEL,
        messages=[{
            "role": "user",
            "content": (
                "Given the following answer, generate 3 questions that this answer could be responding to. "
                "Return ONLY a JSON object with key 'questions' containing an array of 3 strings.\n\n"
                f"Answer:\n{answer}"
            )
        }],
        temperature=0.5,
        response_format={"type": "json_object"},
    )
    try:
        raw = json.loads(gen_resp.choices[0].message.content)
        gen_questions = raw.get("questions", [])
    except Exception:
        return 0.0

    if not gen_questions:
        return 0.0

    # 計算 cosine similarity
    orig_vec = model.encode(question)
    sims = []
    for gq in gen_questions:
        gq_vec = model.encode(gq)
        cos = float(np.dot(orig_vec, gq_vec) / (np.linalg.norm(orig_vec) * np.linalg.norm(gq_vec) + 1e-9))
        sims.append(cos)

    return float(np.mean(sims))


# ════════════════════════════════════════════════════════════════
# Step 4 — Context Recall
# ground_truth 拆成 sentences → 每句問 GPT 能否在 contexts 裡找到
# score = 被 contexts 涵蓋的 sentences 數 / 總 sentences 數
# ════════════════════════════════════════════════════════════════

async def score_context_recall(sample: dict, oai) -> float:
    gt      = sample["ground_truth"]
    context = "\n\n".join(sample["contexts"])

    # 把 ground truth 拆成句子
    sentences = [s.strip() for s in gt.replace(".", ".|").split("|") if s.strip()]
    if not sentences:
        return 0.0

    supported = 0
    for sent in sentences:
        recall_resp = await oai.chat.completions.create(
            model=OPENAI_MODEL,
            messages=[{
                "role": "user",
                "content": (
                    "Can the following statement be directly inferred from the context? "
                    "Answer only YES or NO.\n\n"
                    f"Context:\n{context}\n\nStatement: {sent}"
                )
            }],
            temperature=0,
        )
        if "YES" in recall_resp.choices[0].message.content.upper():
            supported += 1

    return supported / len(sentences)


# ════════════════════════════════════════════════════════════════
# Step 5 — 整合評測
# ════════════════════════════════════════════════════════════════

async def evaluate_all(samples: list[dict], model, oai) -> list[dict]:
    results = []
    total   = len(samples)
    for i, s in enumerate(samples, 1):
        print(f"  Evaluating [{i}/{total}]: {s['question'][:50]}...")
        f, ar, cr = await asyncio.gather(
            score_faithfulness(s, oai),
            score_answer_relevancy(s, model, oai),
            score_context_recall(s, oai),
        )
        results.append({
            "question":         s["question"],
            "answer":           s["answer"],
            "faithfulness":     round(f,  3),
            "answer_relevancy": round(ar, 3),
            "context_recall":   round(cr, 3),
        })
        print(f"    F={f:.2f}  AR={ar:.2f}  CR={cr:.2f}")
    return results


# ════════════════════════════════════════════════════════════════
# Output
# ════════════════════════════════════════════════════════════════

REFUSAL_PHRASE = "根據現有的原典段落，我無法回答這個問題"

def _split_answered(scored: list[dict]) -> tuple[list[dict], list[dict]]:
    """answered: 有資料且系統給出回答；skipped: 無資料且系統正確拒絕。"""
    answered, skipped = [], []
    for r in scored:
        if REFUSAL_PHRASE in r["answer"] and r["context_recall"] == 0.0:
            skipped.append(r)
        else:
            answered.append(r)
    return answered, skipped


def print_summary(scored: list[dict]):
    answered, skipped = _split_answered(scored)
    subset = answered if answered else scored

    f_avg  = np.mean([r["faithfulness"]     for r in subset])
    ar_avg = np.mean([r["answer_relevancy"] for r in subset])
    cr_avg = np.mean([r["context_recall"]   for r in subset])

    print("\n" + "=" * 62)
    print("  RAG EVALUATION RESULTS")
    print(f"  Evaluated: {len(subset)} / {len(scored)} questions", end="")
    if skipped:
        print(f"  ({len(skipped)} skipped — no data in KB)", end="")
    print()
    print("=" * 62)
    for label, val in [
        ("Faithfulness",     f_avg),
        ("Answer Relevancy", ar_avg),
        ("Context Recall",   cr_avg),
    ]:
        bar = "█" * int(val * 30) + "░" * (30 - int(val * 30))
        print(f"  {label:<20} {bar}  {val:.3f}")
    print("=" * 62)
    if skipped:
        print("  Skipped questions (no KB coverage):")
        for r in skipped:
            print(f"    - {r['question'][:70]}")


def save_results(scored: list[dict]):
    answered, skipped = _split_answered(scored)
    subset = answered if answered else scored

    f_avg  = float(np.mean([r["faithfulness"]     for r in subset]))
    ar_avg = float(np.mean([r["answer_relevancy"] for r in subset]))
    cr_avg = float(np.mean([r["context_recall"]   for r in subset]))

    output = {
        "timestamp": datetime.now().isoformat(),
        "model":     OPENAI_MODEL,
        "top_k":     TOP_K,
        "summary": {
            "faithfulness":        round(f_avg,  3),
            "answer_relevancy":    round(ar_avg, 3),
            "context_recall":      round(cr_avg, 3),
            "num_questions":       len(subset),
            "num_skipped_no_data": len(skipped),
        },
        "per_question": scored,
    }
    RESULTS_PATH.write_text(
        json.dumps(output, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )
    print(f"\nSaved → {RESULTS_PATH}")


# ════════════════════════════════════════════════════════════════
# Main
# ════════════════════════════════════════════════════════════════

async def main():
    if not OPENAI_KEY:
        print("ERROR: OPENAI_API_KEY not set in backend/.env")
        return

    questions = json.loads(TEST_PATH.read_text(encoding="utf-8"))
    print(f"Loaded {len(questions)} test questions\n")

    print("Loading embedding model & connecting to Qdrant...")
    embed_model = SentenceTransformer(EMBED_MODEL)
    qdrant      = QdrantClient(url=QDRANT_URL)
    oai         = openai.AsyncOpenAI(api_key=OPENAI_KEY)

    # ── Phase 1: RAG pipeline
    print("\n[Phase 1] Running RAG pipeline...")
    samples = await collect_samples(questions, embed_model, qdrant, oai)

    # ── Phase 2: Evaluation
    print("\n[Phase 2] Evaluating (calls OpenAI per metric per question)...")
    scored = await evaluate_all(samples, embed_model, oai)

    # ── Output
    print_summary(scored)
    save_results(scored)


if __name__ == "__main__":
    asyncio.run(main())
