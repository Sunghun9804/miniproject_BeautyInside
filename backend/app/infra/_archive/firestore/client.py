"""
Firebase Admin 초기화 모듈
"""
from app.core.debug_tools import trace, trace_enabled, brief

import os
from functools import lru_cache
from typing import Optional

from app.core.config import settings
from app.core.logger import get_logger

logger = get_logger(__name__)


if trace_enabled():
    logger.info("[TRACE] module loaded", data={"module": __name__})

# Firebase Admin SDK
_firebase_app = None
_firestore_client = None


@trace("_get_credentials_path")
def _get_credentials_path() -> Optional[str]:
    """serviceAccountKey.json 파일 경로 반환"""
    import sys
    
    # 설정에 명시된 경로가 있으면 우선 사용
    if settings.firebase_credentials_path:
        configured_path = os.path.abspath(settings.firebase_credentials_path)
        if os.path.exists(configured_path):
            logger.debug(f"Using configured path: {configured_path}")
            return configured_path
        else:
            logger.debug(f"Configured path does not exist: {configured_path}")
    
    # 현재 파일 위치 기반 경로들
    script_file = os.path.abspath(__file__)  # backend/app/infra/firestore/client.py
    backend_dir = os.path.dirname(os.path.dirname(os.path.dirname(script_file)))  # backend
    project_root = os.path.dirname(backend_dir)  # 프로젝트 루트
    cwd = os.getcwd()
    
    logger.debug(f"Script file: {script_file}")
    logger.debug(f"Backend dir: {backend_dir}")
    logger.debug(f"Project root: {project_root}")
    logger.debug(f"Current working dir: {cwd}")
    
    # 경로 후보들 (우선순위 순)
    candidates = [
        os.path.join(backend_dir, "serviceAccountKey.json"),  # backend/serviceAccountKey.json (우선 순위 1)
        os.path.join(project_root, "serviceAccountKey.json"),  # 프로젝트루트/serviceAccountKey.json
        os.path.join(project_root, "secrets", "firebase", "serviceAccountKey.json"),
        os.path.join(backend_dir, "secrets", "firebase", "serviceAccountKey.json"),
        os.path.join(cwd, "serviceAccountKey.json"),
        os.path.join(cwd, "backend", "serviceAccountKey.json"),
        os.path.join(cwd, "secrets", "firebase", "serviceAccountKey.json"),
        os.path.join(os.path.expanduser("~"), ".firebase", "serviceAccountKey.json"),
    ]
    
    logger.debug(f"Searching for serviceAccountKey.json in {len(candidates)} locations:")
    for i, path in enumerate(candidates, 1):
        abs_path = os.path.abspath(path)
        exists = os.path.exists(abs_path)
        logger.debug(f"  {i}. {abs_path} {'✓' if exists else '✗'}")
        
        if exists:
            logger.info(f"✓ Found serviceAccountKey.json at: {abs_path}")
            return abs_path
    
    logger.error(f"✗ serviceAccountKey.json not found in any location")
    return None


@trace("init_firebase")
def init_firebase() -> None:
    """Firebase 초기화"""
    global _firebase_app, _firestore_client
    
    if _firebase_app is not None:
        logger.debug("Firebase already initialized")
        return
    
    try:
        import firebase_admin
        from firebase_admin import credentials, firestore
        
        # 인증 정보 설정
        cred_path = _get_credentials_path()
        
        if cred_path:
            logger.debug(f"Attempting to initialize with credentials: {cred_path}")
            cred = credentials.Certificate(cred_path)
            _firebase_app = firebase_admin.initialize_app(cred)
            logger.info(f"Firebase initialized with credentials file: {cred_path}")
        elif settings.firebase_project_id:
            logger.debug(f"Attempting to initialize with project ID: {settings.firebase_project_id}")
            # Application Default Credentials 사용
            _firebase_app = firebase_admin.initialize_app(
                options={"projectId": settings.firebase_project_id}
            )
            logger.info("Firebase initialized with project ID")
        else:
            logger.warning("Firebase credentials not configured (no file or project ID)")
            logger.debug(f"Checked paths: {_get_credentials_path()}")
            raise Exception("Firebase credentials not found. Please configure serviceAccountKey.json or FIREBASE_PROJECT_ID")
        
        # Firestore 클라이언트 초기화
        _firestore_client = firestore.client()
        logger.info("Firestore client initialized successfully")
        
    except Exception as e:
        logger.error(f"Failed to initialize Firebase: {e}")
        _firebase_app = None
        _firestore_client = None
        raise


@trace("get_firestore_client")
def get_firestore_client():
    """Firestore 클라이언트 반환"""
    global _firestore_client
    
    if _firestore_client is None:
        init_firebase()
    
    return _firestore_client


@trace("is_firebase_enabled")
def is_firebase_enabled() -> bool:
    """Firebase가 활성화되어 있는지 확인"""
    # 1. 설정에 명시된 경로나 프로젝트 ID가 있으면 True
    if settings.firebase_credentials_path or settings.firebase_project_id:
        return True
    
    # 2. 자동 감지: 서비스 키 파일이 존재하면 True
    cred_path = _get_credentials_path()
    if cred_path and os.path.exists(cred_path):
        logger.debug(f"Firebase enabled via auto-detected credentials: {cred_path}")
        return True
    
    return False


logger.debug("Firebase configuration loaded", data={"is_enabled": is_firebase_enabled(), "project_id": settings.firebase_project_id, "cred_path": settings.firebase_credentials_path})

class FirestoreClientManager:
    """Firestore 클라이언트 관리자 (의존성 주입용)"""
    
    def __init__(self):
        self._client = None
        logger.debug(f"FirestoreClientManager initialized")
    
    @property
    def client(self):
        # 실시간 상태 확인 (캐시되지 않음)
        enabled = is_firebase_enabled()
        logger.debug(f"Accessing client property: enabled={enabled}")
        
        if not enabled:
            logger.debug("Firebase not enabled, returning None")
            return None
            
        if self._client is None:
            logger.debug("Client is None, calling get_firestore_client()")
            try:
                self._client = get_firestore_client()
                logger.debug(f"Got client: {self._client}")
            except Exception as e:
                logger.error(f"Failed to get Firestore client: {e}")
                return None
        
        return self._client
    
    @property
    def enabled(self) -> bool:
        return is_firebase_enabled()
    
    def collection(self, name: str):
        """컬렉션 참조 반환"""
        client = self.client
        if client is None:
            logger.warning(f"Cannot access collection '{name}': Firebase not enabled or client is None")
            return None
        return client.collection(name)


# 전역 매니저 인스턴스
firestore_manager = FirestoreClientManager()
