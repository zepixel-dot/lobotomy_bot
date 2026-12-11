from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

DATA_DIR = BASE_DIR / "data"
STATIC_DIR = BASE_DIR / "static"

DOC_PATH = DATA_DIR / "lobotomy_abnormalities.json"
EMD_PATH = DATA_DIR / "embedding_index.json"
ENV_PATH = BASE_DIR / ".env"

# 챗봇 기본 정보
CHATBOT_NAME = "로보토미 코퍼레이션 정보 열람 챗봇"
CHATBOT_DESC = "환상체에 대한 정보를 알려드립니다."

# 임베딩 설정
EMBEDDING_MODEL_NAME = "gemini-embedding-2"
EMBEDDING_DIMENSION = 768
TOP_K = 3

# 유사도 경계치 (실험을 하면서 변화시켜봅니다)
# 너무 크면 결과가 안나올 수 있으며, 최소 0.5 이상이어야 함
MIN_SIMILARITY = 0.5

# 생성 모델 설정
GEMINI_MODEL_NAME = "gemini-3.1-flash-lite"
REJECTION_MESSAGE = "기록이 없는 정보입니다."

