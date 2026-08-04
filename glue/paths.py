"""sys.path 세팅 + 클라이언트 쪽 .env 로딩. 다른 glue 모듈은 이 모듈을 먼저 import 한다.

예전에는 여기서 rag/.env 를 읽어야 했다 - 클라이언트가 MySQL 에 직접 붙었으니
DB 접속정보가 필요했다. 지금 클라이언트가 알아야 할 것은 서버 주소 하나뿐이다.

    SKINMATCH_API_BASE=http://10.10.10.190:8000

셸 환경변수로 주거나 프로젝트 루트 .env 에 적어 두면 된다. DB 비밀번호·
chroma_db 경로·Ollama 주소는 이제 클라이언트가 알 필요가 없다(서버만 안다).
"""
import sys
from pathlib import Path

from dotenv import load_dotenv

HERE = Path(__file__).resolve().parent
PROJECT_ROOT = HERE.parent

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# 이미 설정된 환경변수는 덮어쓰지 않는다 - 셸에서 준 값이 이긴다.
load_dotenv(PROJECT_ROOT / ".env")
