"""
Firebase 연예인 임베딩 동기화 - 간단한 버전
직접 Firebase에서 읽어서 로컬에 저장하는 빠른 스크립트

사용법:
  python scripts/sync_celeb_embeddings_simple.py
"""

import sys
from pathlib import Path
import csv
import numpy as np
import os

# Backend 경로 추가
sys.path.insert(0, str(Path(__file__).parent.parent / "backend"))

# 환경 변수 설정: DEBUG 활성화
import os
os.environ['DEBUG'] = 'true'

# 상세 로깅 활성화
import logging
logging.basicConfig(level=logging.DEBUG, format='%(levelname)s - %(name)s - %(message)s')

from app.infra.firestore.client import firestore_manager, init_firebase
from app.infra.celeb_store.paths import celeb_paths
from app.core.logger import get_logger

logger = get_logger(__name__)


def sync_embeddings_from_firebase():
    """Firebase에서 임베딩을 읽어 로컬 파일로 동기화"""
    
    print("\n" + "=" * 80)
    print("🔄 Firebase 연예인 임베딩 동기화")
    print("=" * 80)
    
    # 1. Firebase 초기화
    print("\n[1] Firebase 연결 중...")
    print(f"    현재 작업 디렉토리: {os.getcwd()}")
    print(f"    찾는 경로들:")
    print(f"      - {os.getcwd()}/backend/serviceAccountKey.json")
    print(f"      - {os.getcwd()}/secrets/firebase/serviceAccountKey.json")
    print(f"      - {os.getcwd()}/serviceAccountKey.json")
    
    try:
        init_firebase()
        print(f"\n    Firebase manager enabled: {firestore_manager.enabled}")
        print(f"    Firebase manager client: {firestore_manager.client}")
        
        db = firestore_manager.client
        if db is None:
            raise Exception("Firestore 연결 실패: db is None")
        print("✓ Firebase 연결 성공")
    except Exception as e:
        print(f"✗ Firebase 연결 실패: {e}")
        return False
    
    # 2. Firebase에서 모든 연예인 임베딩 데이터 읽기
    print("\n[2] Firebase에서 연예인 데이터 수집 중...")
    
    all_celebs = {}      # celeb_id → {name, gender, ...}
    all_embeddings = {}  # celeb_id → embedding vector
    
    try:
        collection = db.collection("celeb_embeddings")
        docs = collection.stream()
        
        count = 0
        for doc in docs:
            count += 1
            celeb_id = doc.id
            data = doc.to_dict()
            
            # 메타 정보
            all_celebs[celeb_id] = {
                "celeb_id": celeb_id,
                "celeb_name": data.get("name", celeb_id),
                "name": data.get("name", celeb_id),
                "gender": data.get("gender", ""),
                "birth_year": data.get("birth_year", ""),
                "agency": data.get("agency", "")
            }
            
            # 임베딩 벡터
            if "embedding" in data:
                emb = data["embedding"]
                # 리스트 → numpy 배열
                if isinstance(emb, list):
                    all_embeddings[celeb_id] = np.array(emb, dtype=np.float32)
                elif isinstance(emb, np.ndarray):
                    all_embeddings[celeb_id] = emb.astype(np.float32)
            
            if count % 200 == 0:
                print(f"  → {count}명 수집 중...")
        
        print(f"✓ 총 {count}명의 연예인 수집 완료")
        
    except Exception as e:
        print(f"✗ Firebase 쿼리 실패: {e}")
        return False
    
    if not all_celebs:
        print("✗ 수집된 연예인이 없습니다")
        return False
    
    # 3. celebs.csv 저장
    print(f"\n[3] celebs.csv 저장 중 ({len(all_celebs)}명)...")
    try:
        fieldnames = ["celeb_id", "celeb_name", "name", "gender", "birth_year", "agency"]
        with open(celeb_paths.celebs_csv, 'w', encoding='utf-8', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            # 알파벳 순서로 저장
            for celeb_id in sorted(all_celebs.keys()):
                writer.writerow(all_celebs[celeb_id])
        print(f"✓ celebs.csv 저장 완료: {celeb_paths.celebs_csv}")
    except Exception as e:
        print(f"✗ celebs.csv 저장 실패: {e}")
        return False
    
    # 4. 임베딩 벡터 저장 (embed.npy + ids.npy)
    print(f"\n[4] 임베딩 벡터 저장 중...")
    try:
        celeb_ids = sorted(all_celebs.keys())
        embeddings_list = []
        
        for celeb_id in celeb_ids:
            if celeb_id in all_embeddings:
                embeddings_list.append(all_embeddings[celeb_id])
            else:
                # 임베딩 없으면 영벡터
                embeddings_list.append(np.zeros(512, dtype=np.float32))
        
        # numpy 배열로 변환
        embeddings_array = np.array(embeddings_list, dtype=np.float32)
        ids_array = np.array(celeb_ids, dtype=object)
        
        # 저장
        np.save(str(celeb_paths.embeddings_npy), embeddings_array)
        np.save(str(celeb_paths.ids_npy), ids_array)
        
        print(f"✓ embed.npy 저장: {embeddings_array.shape} {embeddings_array.dtype}")
        print(f"✓ ids.npy 저장: {ids_array.shape}")
        
    except Exception as e:
        print(f"✗ 임베딩 저장 실패: {e}")
        return False
    
    # 5. images.csv 생성 (각 연예인당 neutral expression 이미지)
    print(f"\n[5] images.csv 생성 중...")
    try:
        fieldnames = ["celeb_id", "image_path", "expression"]
        with open(celeb_paths.images_csv, 'w', encoding='utf-8', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for celeb_id in sorted(all_celebs.keys()):
                writer.writerow({
                    "celeb_id": celeb_id,
                    "image_path": f"famous/{celeb_id}_05.jpg",
                    "expression": "neutral"
                })
        print(f"✓ images.csv 생성 완료: {celeb_paths.images_csv}")
    except Exception as e:
        print(f"✗ images.csv 생성 실패: {e}")
        return False
    
    # 완료
    print("\n" + "=" * 80)
    print("✓ 동기화 완료!")
    print("=" * 80)
    print(f"\n📊 결과 요약:")
    print(f"  • 연예인: {len(all_celebs)}명")
    print(f"  • 임베딩: {len(all_embeddings)}명 (임베딩 있는 연예인)")
    print(f"  • 파일 저장 위치: {celeb_paths.data_root}")
    print()
    
    return True


if __name__ == "__main__":
    success = sync_embeddings_from_firebase()
    sys.exit(0 if success else 1)
