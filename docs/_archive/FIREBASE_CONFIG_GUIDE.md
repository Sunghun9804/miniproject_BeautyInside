# Firebase 서비스 키 경로 설정 가이드

## 📋 문제점 분석

### 이전 로직의 문제
```python
# ❌ 문제가 있었던 코드
firebase_credentials_path: Optional[str] = None  # 기본값 None
firebase_project_id: Optional[str] = None        # 기본값 None

def is_firebase_enabled() -> bool:
    return bool(settings.firebase_credentials_path or settings.firebase_project_id)
    # 결과: 두 값 모두 None이면 항상 False!
```

**결과:**
- 파일을 자동으로 찾아도 `is_firebase_enabled()` 가 False 반환
- FirestoreClientManager가 클라이언트를 None으로 반환
- "Firebase initialized successfully" 메시지 후 연결 실패

### 실행 흐름 문제
```
init_firebase() 호출
├─ _get_credentials_path() ✓ 파일 찾음 (backend/serviceAccountKey.json)
├─ Firebase 초기화 ✓ 성공
├─ _firestore_client = firestore.client() ✓ 성공
└─ 하지만 FirestoreClientManager.enabled = False ✗
    └─ client property 접근 시 None 반환
```

---

## ✅ 해결 방법 (3가지)

### 방법 1: `.env` 파일 생성 (권장)

프로젝트 루트에 `.env` 파일 생성:

```bash
# .env 파일
FIREBASE_CREDENTIALS_PATH=backend/serviceAccountKey.json
FIREBASE_PROJECT_ID=the-beauty-inside
```

**장점:**
- 명시적인 설정
- 환경별로 다른 설정 가능
- 보안: `.env`는 `.gitignore`에 포함

---

### 방법 2: 환경 변수로 설정

Windows PowerShell:
```powershell
$env:FIREBASE_CREDENTIALS_PATH="D:\The_Beauty_Inside_my\backend\serviceAccountKey.json"
$env:FIREBASE_PROJECT_ID="the-beauty-inside"
```

또는 영구적으로 설정:
```powershell
[Environment]::SetEnvironmentVariable("FIREBASE_CREDENTIALS_PATH", "backend/serviceAccountKey.json", "User")
[Environment]::SetEnvironmentVariable("FIREBASE_PROJECT_ID", "the-beauty-inside", "User")
```

---

### 방법 3: 자동 감지 (개선된 로직 - 이미 적용됨)

새로운 `is_firebase_enabled()` 함수:

```python
def is_firebase_enabled() -> bool:
    # 1. 설정에 명시된 경로나 프로젝트 ID가 있으면 True
    if settings.firebase_credentials_path or settings.firebase_project_id:
        return True
    
    # 2. 자동 감지: 서비스 키 파일이 존재하면 True
    cred_path = _get_credentials_path()
    if cred_path and os.path.exists(cred_path):
        return True
    
    return False
```

**장점:**
- `.env` 파일이 없어도 작동
- 자동으로 `backend/serviceAccountKey.json` 파일 감지
- 하지만 `settings.firebase_project_id` 기본값 설정 필요

---

## 🔧 현재 설정 상태

### 1. `.env.example` 생성 완료 ✓
- 모든 필수 환경 변수 문서화
- 위치: 프로젝트 루트
- 사용: `cp .env.example .env` 후 값 입력

### 2. `config.py` 개선 완료 ✓
```python
firebase_project_id: Optional[str] = Field(default="the-beauty-inside")
```
- 기본값으로 프로젝트 ID 설정
- 이제 자동 감지가 작동

### 3. `is_firebase_enabled()` 개선 완료 ✓
- 자동 감지 로직 추가
- `.env` 파일이 없어도 파일을 찾으면 활성화

### 4. `FirestoreClientManager` 개선 완료 ✓
```python
@property
def client(self):
    enabled = is_firebase_enabled()  # 캐시되지 않은 실시간 확인
    if not enabled:
        return None
    # ... 클라이언트 반환
```
- 동적으로 활성화 상태 확인
- 초기화 시 한번만 확인하는 문제 해결

---

## 📝 사용 방법

### 1단계: 서비스 키 파일 확인

파일이 다음 위치 중 하나에 있는지 확인:

```
✓ backend/serviceAccountKey.json           (우선순위 1)
✓ 프로젝트루트/serviceAccountKey.json
✓ secrets/firebase/serviceAccountKey.json
✓ ~/.firebase/serviceAccountKey.json
```

현재 위치: `D:\The_Beauty_Inside_my\backend\serviceAccountKey.json` ✓

### 2단계: `.env` 파일 생성 (선택사항)

```bash
cp .env.example .env
```

편집:
```
FIREBASE_CREDENTIALS_PATH=backend/serviceAccountKey.json
FIREBASE_PROJECT_ID=the-beauty-inside
```

### 3단계: 애플리케이션 시작

```bash
cd backend
python -m app.main
```

또는 스크립트 실행:

```bash
python scripts/setup_check.py
python scripts/sync_celeb_embeddings_simple.py
```

---

## 🔍 문제 진단

### 문제: "Firebase initialized successfully" 후 연결 실패

**확인:**
```bash
# 1. 서비스 키 파일 존재 확인
ls -la backend/serviceAccountKey.json

# 2. 설정 확인 (setup_check.py 실행)
python scripts/setup_check.py

# 3. 로그 확인
# DEBUG - Firebase enabled status: is_enabled=True (이렇게 나와야 정상)
# DEBUG - Accessing client property: enabled=True
# DEBUG - Got client: <firestore client object>
```

### 문제: "is_enabled=False" 나오는 경우

**원인 & 해결:**

1. **서비스 키 파일을 찾을 수 없음**
   - 파일이 정확한 경로에 있는지 확인
   - `_get_credentials_path()` 디버그 로그 확인

2. **FIREBASE_PROJECT_ID가 없음**
   - `.env` 파일에서 `FIREBASE_PROJECT_ID` 설정
   - 또는 `config.py`의 기본값 확인

3. **파이어베이스 이미 초기화됨**
   - `_firebase_app`이 None이 아니면 재초기화 스킵
   - 새로운 프로세스에서 다시 시도

---

## 🎯 체크리스트

- [ ] `backend/serviceAccountKey.json` 파일 존재 확인
- [ ] `.env` 파일 생성 (선택) 또는 환경 변수 설정
- [ ] `FIREBASE_PROJECT_ID` 설정 확인
- [ ] `python scripts/setup_check.py` 실행해서 연결 확인
- [ ] 로그에서 `is_enabled=True` 확인
- [ ] `setup.py` 완료 후 동기화 스크립트 실행

---

## 📚 관련 파일

- [.env.example](.env.example) - 환경 변수 템플릿
- [backend/app/core/config.py](backend/app/core/config.py) - 설정 클래스
- [backend/app/infra/firestore/client.py](backend/app/infra/firestore/client.py) - Firebase 클라이언트
- [scripts/setup_check.py](scripts/setup_check.py) - 환경 검증 스크립트

---

## 💡 결론

**변경 사항:**
1. `is_firebase_enabled()` → 자동 감지 기능 추가
2. `FirestoreClientManager` → 동적 상태 확인으로 변경
3. `.env.example` → 모든 환경 변수 문서화
4. `config.py` → `FIREBASE_PROJECT_ID` 기본값 설정

**결과:**
- `.env` 파일 없어도 자동으로 작동 ✓
- 파일을 찾으면 자동으로 Firebase 활성화 ✓
- 명시적 설정으로 우선순위 제어 가능 ✓
