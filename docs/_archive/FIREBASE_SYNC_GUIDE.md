# Firebase 연예인 임베딩 동기화 가이드

## 개요

Firebase Firestore에 저장된 **995명의 연예인 임베딩 데이터**를 로컬 환경의 CSV와 numpy 파일로 동기화합니다.

### 목적

| 목적 | 설명 |
|------|------|
| **로컬 캐시** | Firebase에서 매번 조회할 필요 없이 빠른 오프라인 분석 |
| **성능 향상** | 네트워크 레이턴시 제거 |
| **데이터 통합** | 메타 정보 + 임베딩 벡터 중앙화 |
| **개발 효율** | Firebase 없이도 로컬 개발/테스트 가능 |

### 현재 상태

```
Firebase Firestore
  └─ celeb_embeddings (995명)
     ├─ name (연예인 이름)
     ├─ gender (성별)
     ├─ birth_year (생년)
     ├─ agency (소속사)
     └─ embedding (512차원 벡터)

  ⬇️ 동기화 ⬇️

Local Files
  ├─ data/celebs/meta/celebs.csv
  │  └─ celeb_id, name, gender, birth_year, agency
  ├─ data/celebs/meta/images.csv
  │  └─ celeb_id, image_path, expression
  ├─ data/celebs/embeddings/embed.npy
  │  └─ (995×512) 임베딩 벡터
  └─ data/celebs/embeddings/ids.npy
     └─ 연예인 ID 배열 (995,)
```

---

## 🚀 사용법

### 전제 조건

1. **Firebase 설정**
   - `secrets/firebase/serviceAccountKey.json` 존재
   - Firebase Firestore에 `celeb_embeddings` 컬렉션 존재

2. **Python 환경**
   ```bash
   cd backend
   pip install -r requirements.txt
   ```

### 옵션 1️⃣: 간단한 버전 (추천)

빠르고 간단하게 동기화하려면:

```bash
cd scripts
python sync_celeb_embeddings_simple.py
```

**특징:**
- 직관적인 로직
- 진행 상황 시각적 표시
- 에러 처리 명확

**출력:**
```
================================================================================
🔄 Firebase 연예인 임베딩 동기화
================================================================================

[1] Firebase 연결 중...
✓ Firebase 연결 성공

[2] Firebase에서 연예인 데이터 수집 중...
  → 200명 수집 중...
  → 400명 수집 중...
  → 600명 수집 중...
  → 800명 수집 중...
✓ 총 995명의 연예인 수집 완료

[3] celebs.csv 저장 중 (995명)...
✓ celebs.csv 저장 완료

[4] 임베딩 벡터 저장 중...
✓ embed.npy 저장: (995, 512) float32
✓ ids.npy 저장: (995,)

[5] images.csv 생성 중...
✓ images.csv 생성 완료

================================================================================
✓ 동기화 완료!
================================================================================

📊 결과 요약:
  • 연예인: 995명
  • 임베딩: 995명 (임베딩 있는 연예인)
  • 파일 저장 위치: data/celebs/
```

### 옵션 2️⃣: 고급 버전 (병합 기능)

기존 로컬 데이터와 Firebase 데이터를 병합:

```bash
cd scripts
python sync_celeb_embeddings_from_firebase.py
```

**특징:**
- 로컬 데이터 유지 (덮어쓰지 않음)
- 추가 메타 필드 병합
- 임베딩 누락 시 로그 기록

---

## 📋 프로세스 상세

### Step 1: Firebase 연결

```python
from app.infra.firestore.client import firestore_manager, init_firebase

init_firebase()
db = firestore_manager.get_db()
```

### Step 2: 데이터 수집

```python
collection = db.collection("celeb_embeddings")
for doc in collection.stream():
    celeb_id = doc.id
    data = doc.to_dict()
    # name, gender, birth_year, agency, embedding 추출
```

### Step 3: CSV 저장

```python
# celebs.csv: 연예인 메타정보
# 형식: celeb_id, celeb_name, name, gender, birth_year, agency

with open('data/celebs/meta/celebs.csv', 'w') as f:
    writer = csv.DictWriter(f, fieldnames=[...])
    writer.writeheader()
    for celeb in all_celebs:
        writer.writerow(celeb)
```

### Step 4: 임베딩 벡터 저장

```python
# embed.npy: (995, 512) float32 배열
# ids.npy: 995개 연예인 ID 배열

embeddings = np.array([...], dtype=np.float32)  # (995, 512)
ids = np.array([...], dtype=object)              # (995,)

np.save('data/celebs/embeddings/embed.npy', embeddings)
np.save('data/celebs/embeddings/ids.npy', ids)
```

### Step 5: 이미지 경로 생성

```python
# images.csv: 각 연예인의 이미지 경로
# 형식: celeb_id, image_path, expression

with open('data/celebs/meta/images.csv', 'w') as f:
    for celeb_id in all_celebs:
        writer.writerow({
            'celeb_id': celeb_id,
            'image_path': f'famous/{celeb_id}_05.jpg',
            'expression': 'neutral'
        })
```

---

## 📊 결과 파일 구조

동기화 완료 후:

```
data/celebs/
├─ meta/
│  ├─ celebs.csv
│  │  └─ 995행 (헤더 + 994명)
│  │     celeb_id | celeb_name | name | gender | birth_year | agency
│  │
│  └─ images.csv
│     └─ 995행 (헤더 + 994명 × 1이미지)
│        celeb_id | image_path | expression
│
└─ embeddings/
   ├─ embed.npy
   │  └─ (995, 512) shape, float32 dtype
   │     각 행 = 1명 연예인의 512차원 임베딩 벡터
   │
   └─ ids.npy
      └─ (995,) shape, object dtype
         인덱스 i번째 = embed.npy의 i번째 행에 해당하는 celeb_id
```

---

## 🔍 검증

동기화 완료 후 데이터 검증:

```python
import numpy as np

# 임베딩 데이터 로드
embeddings = np.load('data/celebs/embeddings/embed.npy')
ids = np.load('data/celebs/embeddings/ids.npy', allow_pickle=True)

print(f"Embeddings shape: {embeddings.shape}")  # (995, 512)
print(f"IDs shape: {ids.shape}")                 # (995,)
print(f"First celeb: {ids[0]}")                  # 예: 'RM'
print(f"First embedding: {embeddings[0][:5]}") # [0.1, 0.2, ...]

# CSV 검증
import pandas as pd

celebs = pd.read_csv('data/celebs/meta/celebs.csv')
images = pd.read_csv('data/celebs/meta/images.csv')

print(f"Celebs: {len(celebs)}명")
print(f"Images: {len(images)}개")
print(celebs.head())
print(images.head())
```

---

## ⚠️ 주의사항

### 기존 파일 덮어쓰기

```bash
python sync_celeb_embeddings_simple.py
```

기존 celebs.csv, images.csv가 있다면 **완전히 덮어씀**

### 임베딩 누락 처리

Firebase에 임베딩이 없으면:
- 해당 연예인은 **영벡터 (0, 0, ..., 0)** 로 저장됨
- 임베딩이 없는 연예인 로그 기록

### 메모리 사용량

- 임베딩 벡터: 995 × 512 × 4bytes ≈ **2MB**
- CSV 파일: 수 KB
- 총 메모리: 매우 효율적 ✓

---

## 🔄 정기 동기화

매주/매달 동기화를 자동화하려면:

### Linux/macOS (Cron)

```bash
# crontab -e
# 매주 월요일 02:00에 실행
0 2 * * 1 cd /path/to/beauty-inside && python scripts/sync_celeb_embeddings_simple.py
```

### Windows (Task Scheduler)

```powershell
$action = New-ScheduledTaskAction -Execute "python" -Argument "scripts\sync_celeb_embeddings_simple.py"
$trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday -At 2am
Register-ScheduledTask -TaskName "Sync Celeb Embeddings" -Action $action -Trigger $trigger
```

---

## 🐛 문제 해결

### Firebase 연결 실패

```
✗ Firebase 연결 실패: Firestore 연결 실패 (serviceAccountKey.json 확인)
```

**원인 분석 및 해결 방법:**

1. **serviceAccountKey.json 위치 확인**
   ```bash
   # 예상 위치들:
   secrets/firebase/serviceAccountKey.json          # ✓ 우선 순위 1
   ./secrets/firebase/serviceAccountKey.json
   ~/.firebase/serviceAccountKey.json
   ```
   
   **해결**:
   ```bash
   # 파일 존재 확인
   ls -la secrets/firebase/serviceAccountKey.json
   
   # 없으면 Firebase 콘솔에서 다운로드
   # Firebase Console → Project Settings → Service Accounts → Generate New Private Key
   ```

2. **파일 권한 확인**
   ```bash
   chmod 600 secrets/firebase/serviceAccountKey.json
   ```

3. **JSON 파일 유효성 확인**
   ```bash
   python -c "import json; json.load(open('secrets/firebase/serviceAccountKey.json'))"
   ```

4. **Firebase 프로젝트 ID 확인**
   ```bash
   cat secrets/firebase/serviceAccountKey.json | grep project_id
   ```

5. **환경 변수 설정 (선택)**
   ```bash
   # .env 파일에 다음 추가
   FIREBASE_CREDENTIALS_PATH="secrets/firebase/serviceAccountKey.json"
   FIREBASE_PROJECT_ID="your-project-id"
   ```

### Firestore 컬렉션 없음

```
✗ Firebase 쿼리 실패: PERMISSION_DENIED
또는
✗ Firebase 쿼리 실패: NOT_FOUND
```

**해결:**
1. Firebase 콘솔에서 `celeb_embeddings` 컬렉션 존재 확인
2. Firestore 보안 규칙 확인
   ```
   allow read, write: if request.auth.uid != null;
   ```
3. 서비스 계정 권한 확인:
   - Editor 역할 이상 필요

### 임베딩 벡터 형식 오류

```
✗ 임베딩 벡터 차원 오류
```

**원인:** Firebase에 저장된 임베딩이 512차원이 아님

**해결:** 스크립트의 임베딩 변환 로직 수정
```python
# embed.npy의 차원이 512인지 확인
embeddings = np.load('data/celebs/embeddings/embed.npy')
assert embeddings.shape[1] == 512, f"Expected 512, got {embeddings.shape[1]}"
```

### 메모리 부족

```
MemoryError: Unable to allocate array
```

**해결:**
- 시스템 메모리 확인 (2MB 필요, 실제로는 충분함)
- 불필요한 프로세스 종료
- 다른 Python 프로세스 확인

### 속성 오류: 'FirestoreClientManager' object has no attribute 'get_db'

```
✗ Firebase 연결 실패: 'FirestoreClientManager' object has no attribute 'get_db'
```

**원인:** 스크립트에서 `firestore_manager.get_db()` 호출했는데, 실제 메서드는 `client` 속성

**해결:** 자동 수정됨 (최신 버전 확인)
```python
# 잘못된 코드
db = firestore_manager.get_db()

# 올바른 코드
db = firestore_manager.client
```

---

## 📞 문의

문제 발생 시:
1. 로그 파일 확인: `backend/logs/`
2. 스크립트 로그 출력 확인
3. Firebase 콘솔에서 데이터 구조 확인

