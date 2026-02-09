"""
Firebase에서 연예인 임베딩 데이터를 가져와 로컬 CSV에 병합하는 스크립트

의도:
  1. Firebase Firestore의 모든 연예인 임베딩 데이터 수집
  2. 로컬 celebs.csv, images.csv에 병합
  3. embed.npy, ids.npy와 동기화
  4. 로컬 캐시 구축으로 오프라인 분석 지원
  
처리:
  - Firebase → embeddings 컬렉션에서 모든 문서 읽기
  - 각 연예인의 임베딩 벡터와 메타데이터 추출
  - CSV 파일 업데이트 (ID, 이름, 성별, 생년 등)
  - 임베딩 벡터를 npz 또는 pickle 형식으로 저장
"""

import sys
import json
from pathlib import Path
from typing import Dict, List, Optional
import csv
import logging

import numpy as np

# Backend 경로 추가
backend_path = Path(__file__).parent.parent / "backend"
sys.path.insert(0, str(backend_path))

from app.infra.firestore.client import firestore_manager, init_firebase
from app.core.logger import get_logger
from app.infra.celeb_store.paths import celeb_paths

logger = get_logger(__name__)

# 로깅 설정
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)


class CelebEmbeddingSync:
    """Firebase 임베딩 동기화 매니저"""
    
    COLLECTION_NAME = "celeb_embeddings"  # Firebase 컬렉션명 (확인 필요)
    
    def __init__(self):
        """초기화"""
        self.celebs_data: Dict[str, Dict] = {}  # celeb_id → {name, gender, birth_year, agency, ...}
        self.embeddings_data: Dict[str, np.ndarray] = {}  # celeb_id → embedding vector
        
    def init_firebase_connection(self) -> bool:
        """Firebase 연결 초기화"""
        try:
            init_firebase()
            if firestore_manager.enabled and firestore_manager.client is not None:
                logger.info("✓ Firebase 연결 성공")
                return True
            else:
                logger.error("✗ Firebase 비활성화됨 (serviceAccountKey.json 확인)")
                return False
        except Exception as e:
            logger.error(f"✗ Firebase 초기화 실패: {e}")
            return False
    
    def fetch_embeddings_from_firebase(self) -> Dict[str, Dict]:
        """
        Firebase Firestore에서 연예인 임베딩 데이터 수집
        
        반환:
          {celeb_id: {name, gender, birth_year, agency, embedding: [...]}}
        """
        logger.info("🔄 Firebase에서 연예인 임베딩 데이터 수집 중...")
        
        celeb_embeddings = {}
        
        try:
            # Firestore 접근
            db = firestore_manager.client
            if db is None:
                logger.error("Firestore 연결 실패")
                return celeb_embeddings
            
            # celeb_embeddings 컬렉션 쿼리
            collection_ref = db.collection("celeb_embeddings")
            docs = collection_ref.stream()
            
            count = 0
            for doc in docs:
                count += 1
                doc_data = doc.to_dict()
                celeb_id = doc.id  # 문서 ID가 celeb_id
                
                # 임베딩 벡터 추출 (배열이거나 pickle된 바이너리)
                embedding = None
                if "embedding" in doc_data:
                    emb_value = doc_data["embedding"]
                    # 배열 형식인 경우
                    if isinstance(emb_value, list):
                        embedding = np.array(emb_value, dtype=np.float32)
                    # numpy 배열 형식인 경우
                    elif isinstance(emb_value, np.ndarray):
                        embedding = emb_value.astype(np.float32)
                
                celeb_embeddings[celeb_id] = {
                    "name": doc_data.get("name", ""),
                    "gender": doc_data.get("gender"),
                    "birth_year": doc_data.get("birth_year"),
                    "agency": doc_data.get("agency"),
                    "image_path": doc_data.get("image_path"),
                    "expression": doc_data.get("expression", "neutral"),
                    "embedding": embedding,
                    "raw_data": doc_data
                }
                
                if count % 100 == 0:
                    logger.info(f"  {count} 명 수집 완료...")
            
            logger.info(f"✓ 총 {count}명의 연예인 데이터 수집 완료")
            return celeb_embeddings
            
        except Exception as e:
            logger.error(f"✗ Firebase 쿼리 실패: {e}")
            return celeb_embeddings
    
    def load_local_csv_files(self) -> tuple[Dict[str, Dict], Dict[str, Dict]]:
        """로컬 CSV 파일 로드"""
        celebs_map = {}  # celeb_id → {name, gender, ...}
        images_map = {}  # (celeb_id, expression) → {image_path}
        
        # celebs.csv 로드
        if celeb_paths.celebs_csv.exists():
            logger.info(f"📂 celebs.csv 로드: {celeb_paths.celebs_csv}")
            with open(celeb_paths.celebs_csv, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                for row in reader:
                    celeb_id = row.get("celeb_id", "")
                    celebs_map[celeb_id] = row
            logger.info(f"  → {len(celebs_map)}명 로드")
        
        # images.csv 로드
        if celeb_paths.images_csv.exists():
            logger.info(f"📂 images.csv 로드: {celeb_paths.images_csv}")
            with open(celeb_paths.images_csv, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                for row in reader:
                    celeb_id = row.get("celeb_id", "")
                    expr = row.get("expression", "neutral")
                    images_map[(celeb_id, expr)] = row
            logger.info(f"  → {len(images_map)}개 이미지 로드")
        
        return celebs_map, images_map
    
    def merge_and_save(self, firebase_data: Dict, local_celebs: Dict, local_images: Dict) -> None:
        """
        Firebase 데이터와 로컬 데이터 병합 및 저장
        """
        logger.info("🔄 데이터 병합 중...")
        
        # 병합된 celebs 데이터
        merged_celebs = dict(local_celebs)  # 로컬 데이터 유지
        
        # 병합된 images 데이터
        merged_images = dict(local_images)  # 로컬 데이터 유지
        
        # Firebase 데이터 추가
        new_celebs_count = 0
        new_images_count = 0
        
        for celeb_id, data in firebase_data.items():
            # celebs 데이터 추가/업데이트
            if celeb_id not in merged_celebs:
                merged_celebs[celeb_id] = {
                    "celeb_id": celeb_id,
                    "celeb_name": data.get("name", celeb_id),
                    "name": data.get("name", celeb_id)
                }
                new_celebs_count += 1
            
            # 추가 필드 병합
            merged_celebs[celeb_id].update({
                "gender": data.get("gender", ""),
                "birth_year": data.get("birth_year", ""),
                "agency": data.get("agency", "")
            })
            
            # images 데이터 추가
            expr = data.get("expression", "neutral")
            key = (celeb_id, expr)
            if key not in merged_images:
                image_path = data.get("image_path", f"famous/{celeb_id}_{expr}.jpg")
                merged_images[key] = {
                    "celeb_id": celeb_id,
                    "image_path": image_path,
                    "expression": expr
                }
                new_images_count += 1
        
        # celebs.csv 저장
        logger.info(f"💾 celebs.csv 저장 중 ({len(merged_celebs)}명)...")
        self._save_celebs_csv(merged_celebs)
        logger.info(f"  ✓ {new_celebs_count}명 추가, 총 {len(merged_celebs)}명")
        
        # images.csv 저장
        logger.info(f"💾 images.csv 저장 중 ({len(merged_images)}개)...")
        self._save_images_csv(merged_images)
        logger.info(f"  ✓ {new_images_count}개 추가, 총 {len(merged_images)}개")
        
        # 임베딩 데이터 저장
        logger.info("💾 임베딩 벡터 저장 중...")
        self._save_embeddings(firebase_data, merged_celebs)
    
    def _save_celebs_csv(self, celebs_map: Dict) -> None:
        """celebs.csv 저장"""
        output_path = celeb_paths.celebs_csv
        
        # 헤더 정의
        fieldnames = ["celeb_id", "celeb_name", "name", "gender", "birth_year", "agency"]
        
        with open(output_path, 'w', encoding='utf-8', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames, restval="")
            writer.writeheader()
            
            # 정렬된 순서로 저장
            for celeb_id in sorted(celebs_map.keys()):
                row = celebs_map[celeb_id]
                # 기본값 설정
                output_row = {
                    "celeb_id": row.get("celeb_id", celeb_id),
                    "celeb_name": row.get("celeb_name", row.get("name", celeb_id)),
                    "name": row.get("name", celeb_id),
                    "gender": row.get("gender", ""),
                    "birth_year": row.get("birth_year", ""),
                    "agency": row.get("agency", "")
                }
                writer.writerow(output_row)
    
    def _save_images_csv(self, images_map: Dict) -> None:
        """images.csv 저장"""
        output_path = celeb_paths.images_csv
        
        fieldnames = ["celeb_id", "image_path", "expression"]
        
        with open(output_path, 'w', encoding='utf-8', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames, restval="")
            writer.writeheader()
            
            # 정렬된 순서로 저장
            for (celeb_id, expr) in sorted(images_map.keys()):
                row = images_map[(celeb_id, expr)]
                output_row = {
                    "celeb_id": row.get("celeb_id", celeb_id),
                    "image_path": row.get("image_path", ""),
                    "expression": row.get("expression", expr)
                }
                writer.writerow(output_row)
    
    def _save_embeddings(self, firebase_data: Dict, celebs_map: Dict) -> None:
        """임베딩 벡터를 npz 파일로 저장"""
        logger.info("  🔄 임베딩 벡터 구성 중...")
        
        # celeb_id 목록 정렬
        celeb_ids = sorted(celebs_map.keys())
        
        # 임베딩 벡터 배열 생성
        embeddings_list = []
        ids_list = []
        missing_count = 0
        
        for celeb_id in celeb_ids:
            if celeb_id in firebase_data and firebase_data[celeb_id].get("embedding") is not None:
                embedding = firebase_data[celeb_id]["embedding"]
                embeddings_list.append(embedding)
                ids_list.append(celeb_id)
            else:
                # 임베딩이 없으면 zero vector 사용
                embeddings_list.append(np.zeros(512, dtype=np.float32))
                ids_list.append(celeb_id)
                missing_count += 1
        
        # numpy 배열로 변환
        embeddings_array = np.array(embeddings_list, dtype=np.float32)
        ids_array = np.array(ids_list, dtype=object)
        
        # embed.npy 저장
        np.save(str(celeb_paths.embeddings_npy), embeddings_array)
        logger.info(f"  ✓ embed.npy: {embeddings_array.shape} (float32)")
        
        # ids.npy 저장
        np.save(str(celeb_paths.ids_npy), ids_array)
        logger.info(f"  ✓ ids.npy: {ids_array.shape} (object)")
        
        if missing_count > 0:
            logger.warning(f"  ⚠ {missing_count}명의 임베딩 누락 (zero vector 대체)")
    
    def run(self) -> bool:
        """전체 동기화 실행"""
        logger.info("=" * 80)
        logger.info("Firebase 연예인 임베딩 동기화 시작")
        logger.info("=" * 80)
        
        # 1. Firebase 연결
        if not self.init_firebase_connection():
            logger.error("Firebase 연결 실패. 종료합니다.")
            return False
        
        # 2. Firebase에서 임베딩 데이터 수집
        firebase_data = self.fetch_embeddings_from_firebase()
        if not firebase_data:
            logger.error("Firebase 데이터를 가져올 수 없습니다.")
            return False
        
        # 3. 로컬 CSV 로드
        local_celebs, local_images = self.load_local_csv_files()
        
        # 4. 병합 및 저장
        self.merge_and_save(firebase_data, local_celebs, local_images)
        
        logger.info("=" * 80)
        logger.info("✓ 동기화 완료!")
        logger.info("=" * 80)
        logger.info(f"📊 최종 결과:")
        logger.info(f"  - 연예인: {len(local_celebs)} → {len(local_celebs) + len([c for c in firebase_data if c not in local_celebs])}")
        logger.info(f"  - 이미지: {len(local_images)} → {len(local_images) + len(firebase_data)}")
        logger.info(f"  - 임베딩: embed.npy (크기: {firebase_data}×512)")
        
        return True


def main():
    """메인 실행"""
    syncer = CelebEmbeddingSync()
    success = syncer.run()
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
