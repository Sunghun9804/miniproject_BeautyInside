from __future__ import annotations
import os, re, json
from pathlib import Path

import numpy as np
import pandas as pd

OUT_ROOT = Path("data/celebs")
OUT_EMB = OUT_ROOT / "embeddings"
OUT_META = OUT_ROOT / "meta"

def ensure_dirs():
    OUT_EMB.mkdir(parents=True, exist_ok=True)
    OUT_META.mkdir(parents=True, exist_ok=True)

def parse_gs(uri: str):
    m = re.match(r"^gs://([^/]+)/(.+)$", uri)
    if not m:
        raise ValueError(uri)
    return m.group(1), m.group(2)

def find_gs_uris(doc: dict) -> dict:
    out = {}
    def scan(d: dict):
        for _, v in d.items():
            if isinstance(v, str) and v.startswith("gs://"):
                low = v.lower()
                if low.endswith("embed.npy"): out["embed"] = v
                elif low.endswith("ids.npy"): out["ids"] = v
                elif low.endswith("expr_index.json"): out["expr"] = v
                elif low.endswith("celebs.csv"): out["celebs"] = v
                elif low.endswith("images.csv"): out["images"] = v
        if isinstance(d.get("artifacts"), dict):
            scan(d["artifacts"])
    scan(doc)
    return out

def download_gs(uri: str, dst: Path, project_id: str):
    from google.cloud import storage
    client = storage.Client(project=project_id)
    b, name = parse_gs(uri)
    blob = client.bucket(b).blob(name)
    dst.parent.mkdir(parents=True, exist_ok=True)
    blob.download_to_filename(str(dst))
    if dst.stat().st_size <= 0:
        raise SystemExit(f"[FAIL] downloaded 0-byte: {dst}")

def write_min_images_csv():
    pd.DataFrame(columns=["celeb_id","image_path","expression"]).to_csv(
        OUT_META / "images.csv", index=False, encoding="utf-8"
    )

def write_expr_index_v1_from_embed():
    embed = np.load(OUT_EMB / "embed.npy")
    N = int(embed.shape[0])
    expr = {k: list(range(N)) for k in ["smile","sad","surprise","neutral"]}
    (OUT_EMB / "expr_index.json").write_text(json.dumps(expr, ensure_ascii=False), encoding="utf-8")

def _safe_str(x):
    return "" if x is None else str(x)

def build_from_firestore(db, collection: str, embedding_id: str, limit: int):
    """
    Firestore형: 여러 문서를 읽어서 5개 아티팩트 생성
    - embed.npy: (N,D) float32
    - ids.npy: (N,) dtype=str (pickle 없이 로드 가능)
    - celebs.csv: celeb_id, celeb_name
    - images.csv: celeb_id, image_path, expression
    - expr_index.json: expression -> [row_index...]
    """
    ensure_dirs()

    # 1) embedding_id로 최대한 좁혀서 읽기(없으면 fallback)
    q = db.collection(collection).where("embedding_id", "==", embedding_id).limit(limit)
    docs = list(q.stream())  # 문서 수만큼 read 발생 (limit으로 통제)

    if len(docs) == 0:
        # fallback: 컬렉션 앞에서 limit개만
        docs = list(db.collection(collection).limit(limit).stream())

    rows = []
    for s in docs:
        d = s.to_dict() or {}
        celeb_id = _safe_str(d.get("celeb_id")).strip()
        emb = d.get("embedding")
        if not celeb_id or not isinstance(emb, list) or len(emb) == 0:
            continue
        expr = _safe_str(d.get("expression")).strip()
        img = _safe_str(d.get("image_path")).strip()

        rows.append({
            "celeb_id": celeb_id,
            "celeb_name": _safe_str(d.get("celeb_name") or d.get("name") or celeb_id),
            "expression": expr,
            "image_path": img,
            "embedding": emb,
        })

    if not rows:
        raise SystemExit("[FAIL] No usable embedding docs found (check embedding_id / limit / fields).")

    # 2) D 고정(길이 다른 건 제외)
    D = len(rows[0]["embedding"])
    kept = [r for r in rows if len(r["embedding"]) == D]

    # 3) celeb_id 기준 중복 제거(첫 번째만 채택: 통합 우선)
    seen = set()
    uniq = []
    for r in kept:
        if r["celeb_id"] in seen:
            continue
        seen.add(r["celeb_id"])
        uniq.append(r)

    ids = [r["celeb_id"] for r in uniq]
    embed = np.array([r["embedding"] for r in uniq], dtype="float32")
    ids_arr = np.array(ids, dtype=str)  # 중요: allow_pickle=False로 로드 가능

    np.save(OUT_EMB / "embed.npy", embed)
    np.save(OUT_EMB / "ids.npy", ids_arr)

    celebs_df = pd.DataFrame([{"celeb_id": r["celeb_id"], "celeb_name": r["celeb_name"]} for r in uniq])

    # ✅ 로더(CelebInfo.from_csv_row)가 기대하는 필드 보장
    if "celeb_name" not in celebs_df.columns:
        celebs_df["celeb_name"] = celebs_df["celeb_id"]

    celebs_df["name"] = celebs_df["celeb_name"].astype(str)
    mask = celebs_df["name"].str.strip().eq("")
    celebs_df.loc[mask, "name"] = celebs_df.loc[mask, "celeb_id"].astype(str)

    # 컬럼 순서 고정 (통합 안정)
    celebs_df = celebs_df[["celeb_id", "celeb_name", "name"]]

    celebs_df.to_csv(OUT_META / "celebs.csv", index=False, encoding="utf-8")


    images_df = pd.DataFrame([{"celeb_id": r["celeb_id"], "image_path": r["image_path"], "expression": r["expression"]} for r in uniq])
    images_df.to_csv(OUT_META / "images.csv", index=False, encoding="utf-8")

    expr_map = {}
    for i, r in enumerate(uniq):
        k = r["expression"] if r["expression"] else "unknown"
        expr_map.setdefault(k, []).append(i)

    # v1 기본 라벨도 키만 보장(없으면 빈 리스트)
    for k in ["smile","sad","surprise","neutral"]:
        expr_map.setdefault(k, [])

    (OUT_EMB / "expr_index.json").write_text(json.dumps(expr_map, ensure_ascii=False), encoding="utf-8")

    print(f"[OK] built from Firestore: N={embed.shape[0]} D={embed.shape[1]} (embedding_id={embedding_id})")

def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--inspect", action="store_true", help="문서 키만 출력")
    ap.add_argument("--download", action="store_true", help="gs:// 경로가 있으면 다운로드 실행")
    ap.add_argument("--build", action="store_true", help="Firestore형(embedding 필드)에서 아티팩트 빌드")
    ap.add_argument("--limit", type=int, default=300, help="build 시 최대 문서 수(읽기 수)")
    args = ap.parse_args()

    project_id = os.getenv("FIREBASE_PROJECT_ID", "the-beauty-inside")
    collection = os.getenv("COLLECTION", "celeb_embeddings")
    doc_id = os.getenv("DOC_ID", "RM_original")
    cred_path = os.getenv("GOOGLE_APPLICATION_CREDENTIALS", "")

    if not cred_path or not Path(cred_path).exists():
        raise SystemExit("Set GOOGLE_APPLICATION_CREDENTIALS to serviceAccount json path")

    ensure_dirs()

    import firebase_admin
    from firebase_admin import credentials, firestore
    if not firebase_admin._apps:
        firebase_admin.initialize_app(credentials.Certificate(cred_path), {"projectId": project_id})
    db = firestore.client()

    snap = db.collection(collection).document(doc_id).get()  # 읽기 1회
    if not snap.exists:
        raise SystemExit(f"Document not found: {collection}/{doc_id}")
    doc = snap.to_dict() or {}

    print("[INFO] keys:", sorted(doc.keys()))
    uris = find_gs_uris(doc)
    print("[INFO] detected gs:// artifacts:", uris)

    if args.inspect and not (args.download or args.build):
        print("[DONE] inspect only (no downloads/build).")
        return

    if args.build:
        embedding_id = os.getenv("EMBEDDING_ID") or doc.get("embedding_id") or doc_id
        build_from_firestore(db, collection, str(embedding_id), int(args.limit))
        return

    if not args.download:
        raise SystemExit("Refuse to do work without --download or --build (safety).")

    if "embed" in uris: download_gs(uris["embed"], OUT_EMB/"embed.npy", project_id)
    if "ids" in uris: download_gs(uris["ids"], OUT_EMB/"ids.npy", project_id)
    if "celebs" in uris: download_gs(uris["celebs"], OUT_META/"celebs.csv", project_id)
    if "images" in uris: download_gs(uris["images"], OUT_META/"images.csv", project_id)
    if "expr" in uris: download_gs(uris["expr"], OUT_EMB/"expr_index.json", project_id)

    if not (OUT_META/"images.csv").exists(): write_min_images_csv()
    if not (OUT_EMB/"expr_index.json").exists(): write_expr_index_v1_from_embed()

    print("[OK] download done. now run verify.")

if __name__ == "__main__":
    main()
