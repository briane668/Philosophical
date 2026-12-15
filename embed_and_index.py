"""
embed_and_index.py
讀取 meditations_chunks.json，用多語言 embedding 模型向量化，寫入 Qdrant。
"""

import json
from pathlib import Path

from sentence_transformers import SentenceTransformer
from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    VectorParams,
    PointStruct,
)

# ── 設定 ────────────────────────────────────────────
CHUNKS_PATH = Path(__file__).parent / "meditations_chunks.json"
QDRANT_URL  = "http://localhost:6333"
COLLECTION  = "philosophy"
MODEL_NAME  = "paraphrase-multilingual-MiniLM-L12-v2"  # 支援中文問、英文語料
VECTOR_DIM  = 384
BATCH_SIZE  = 64
# ────────────────────────────────────────────────────


def main():
    # 1. 載入 chunks
    chunks = json.loads(CHUNKS_PATH.read_text(encoding="utf-8"))
    print(f"Loaded {len(chunks)} chunks")

    # 2. 載入 embedding 模型
    print(f"Loading model: {MODEL_NAME} ...")
    model = SentenceTransformer(MODEL_NAME)

    # 3. 向量化（批次）
    texts = [c["text"] for c in chunks]
    print("Embedding ...")
    vectors = model.encode(texts, batch_size=BATCH_SIZE, show_progress_bar=True)
    print(f"Vectors shape: {vectors.shape}")

    # 4. 連接 Qdrant，建立 collection
    client = QdrantClient(url=QDRANT_URL)

    # 若已存在先刪除（方便重跑）
    existing = [c.name for c in client.get_collections().collections]
    if COLLECTION in existing:
        print(f"Collection '{COLLECTION}' exists, recreating ...")
        client.delete_collection(COLLECTION)

    client.create_collection(
        collection_name=COLLECTION,
        vectors_config=VectorParams(size=VECTOR_DIM, distance=Distance.COSINE),
    )
    print(f"Collection '{COLLECTION}' created")

    # 5. 寫入 points（批次）
    print("Uploading to Qdrant ...")
    points = [
        PointStruct(
            id=chunk["id"],
            vector=vectors[i].tolist(),
            payload={
                "book":    chunk["book"],
                "section": chunk["section"],
                "text":    chunk["text"],
                "source":  chunk["source"],
            },
        )
        for i, chunk in enumerate(chunks)
    ]

    for start in range(0, len(points), BATCH_SIZE):
        batch = points[start : start + BATCH_SIZE]
        client.upsert(collection_name=COLLECTION, points=batch)
        print(f"  Uploaded {min(start + BATCH_SIZE, len(points))}/{len(points)}")

    # 6. 驗證
    info = client.get_collection(COLLECTION)
    print(f"\nDone! Collection '{COLLECTION}': {info.points_count} points")


if __name__ == "__main__":
    main()
