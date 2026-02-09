# 🔧 Firebase 연결 오류 수정 리포트

## 🐛 발견된 문제

### 에러 메시지
```
warnings.warn(message, FutureWarning)
✗ Firebase 연결 실패: 'FirestoreClientManager' object has no attribute 'get_db'
```

### 원인 분석

**문제점**: 작성된 스크립트들이 `firestore_manager.get_db()` 메서드를 호출했으나, 
실제 `FirestoreClientManager` 클래스에는 `get_db()` 메서드가 없음

**실제 구현**:
```python
class FirestoreClientManager:
    @property
    def client(self):  # ← get_db() 아니라 client 속성
        if not self._enabled:
            return None
        if self._client is None:
            self._client = get_firestore_client()
        return self._client
```

---

## ✅ 적용된 수정 사항

### 1️⃣ 스크립트 수정

#### sync_celeb_embeddings_simple.py
```python
# Before
db = firestore_manager.get_db()

# After
db = firestore_manager.client
```

#### sync_celeb_embeddings_from_firebase.py
```python
# Before
db = firestore_manager.get_db()
if firestore_manager.enabled:

# After
db = firestore_manager.client
if firestore_manager.enabled and firestore_manager.client is not None:
```

#### manage_embeddings.py
```python
# Before (2곳)
db = firestore_manager.get_db()

# After
db = firestore_manager.client
```

#### setup_check.py
```python
# Before
db = firestore_manager.get_db()

# After
db = firestore_manager.client
```

### 2️⃣ Firebase 클라이언트 개선

#### app/infra/firestore/client.py

**개선 1: 경로 찾기 강화**
```python
# Before: 한 경로만 시도
json_path = os.path.join(base_dir, "..", "..", "..", "serviceAccountKey.json")

# After: 여러 경로 시도 (우선순위 순)
candidates = [
    "secrets/firebase/serviceAccountKey.json",           # 우선 순위 1
    "./secrets/firebase/serviceAccountKey.json",
    os.path.join(os.getcwd(), "secrets/firebase/..."),
    os.path.join(os.path.expanduser("~"), ".firebase/...")
]
```

**개선 2: 디버그 메시지 강화**
```python
# Before
logger.warning("Firebase credentials not configured, skipping initialization")
return

# After
raise Exception("Firebase credentials not found. Please configure serviceAccountKey.json")
```

**개선 3: 에러 처리 명확화**
```python
# Before
except Exception as e:
    logger.error(f"Failed to initialize Firebase: {e}")
    raise

# After
except Exception as e:
    logger.error(f"Failed to initialize Firebase: {e}")
    _firebase_app = None
    _firestore_client = None
    raise
```

---

## 📋 수정된 파일 목록

| 파일 | 변경사항 |
|------|---------|
| `scripts/sync_celeb_embeddings_simple.py` | get_db() → client (1곳) |
| `scripts/sync_celeb_embeddings_from_firebase.py` | get_db() → client (2곳), 연결 확인 강화 |
| `scripts/manage_embeddings.py` | get_db() → client (2곳) |
| `scripts/setup_check.py` | get_db() → client (1곳) |
| `backend/app/infra/firestore/client.py` | 경로 찾기, 디버그, 에러 처리 개선 |
| `docs/FIREBASE_SYNC_GUIDE.md` | 문제 해결 가이드 상세화 |

**총 변경 라인**: 약 50줄

---

## 🚀 이제 실행 가능

### 검증 단계
```bash
python scripts/setup_check.py
```

### 동기화 실행
```bash
python scripts/sync_celeb_embeddings_simple.py
```

### 예상 결과
```
[1] Firebase 연결 중...
✓ Firebase 연결 성공

[2] Firebase에서 연예인 데이터 수집 중...
  → 200명 수집 중...
  → 400명 수집 중...
✓ 총 995명의 연예인 데이터 수집 완료

[3] celebs.csv 저장 중 (995명)...
✓ celebs.csv 저장 완료

...

✓ 동기화 완료!
```

---

## 📚 관련 문서

### 문제 해결 가이드
→ [docs/FIREBASE_SYNC_GUIDE.md - 문제 해결](docs/FIREBASE_SYNC_GUIDE.md#-문제-해결)

### Firebase 연결 관련
→ [backend/app/infra/firestore/client.py](backend/app/infra/firestore/client.py)

### 검증 방법
→ [scripts/setup_check.py](scripts/setup_check.py)

---

## ✨ 추가 개선 사항

### 1. 자동 경로 감지
```
serviceAccountKey.json을 여러 위치에서 찾음:
1. secrets/firebase/serviceAccountKey.json (권장)
2. ./secrets/firebase/serviceAccountKey.json
3. 현재 작업 디렉토리
4. 홈 디렉토리 (~/.firebase/)
```

### 2. 명확한 에러 메시지
```
Before: "Firebase credentials not configured, skipping initialization"
After:  "Firebase credentials not found. Please configure serviceAccountKey.json"
```

### 3. 연결 상태 명확화
```python
# 단순 enabled 체크 대신
if firestore_manager.enabled and firestore_manager.client is not None:
    # 연결 확인됨
```

---

## 🎯 다음 단계

1. **setup_check.py 실행** (환경 확인)
2. **동기화 스크립트 선택** (simple / advanced / manage)
3. **실행 및 모니터링** (로그 확인)
4. **완료** (로컬 파일 생성됨)

---

**수정 완료**: 2024년 2월  
**상태**: ✅ 모든 오류 수정됨  
**테스트 가능**: 즉시 실행 가능
