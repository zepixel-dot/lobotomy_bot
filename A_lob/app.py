import os
import json
from contextlib import asynccontextmanager

import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from google import genai

from config import (
    ENV_PATH, DOC_PATH, MIN_SIMILARITY, REJECTION_MESSAGE,
    STATIC_DIR, TOP_K
)
from embedding_service import load_or_create_doc_index
from llm_service import generate_answer
from retrieval_service import filter_results_by_similarity, retrieve_docs_by_embedding

SKIP_CONTEXT_KEYS = {
    "id",
    "title",
    "환상체 이름",
    "출처_URL",
    "source",
    "이미지_URL",
    "이미지_경로",
}


class QuestionRequest(BaseModel):
    question: str = Field(min_length=1)


def create_gemini_client():
    load_dotenv(ENV_PATH)
    api_key = os.getenv("GEMINI_API_KEY")
    if api_key is None:
        raise RuntimeError(".env 파일에서 GEMINI_API_KEY가 없습니다.")
    return genai.Client(api_key=api_key)


def _is_meaningful(val) -> bool:
    if val is None:
        return False
    if isinstance(val, str):
        s = val.strip()
        return bool(s) and s != "정보 없음"
    if isinstance(val, (list, tuple, dict, set)):
        return len(val) > 0
    return True


def _format_nested_value(val) -> str:
    if isinstance(val, dict):
        parts = []
        for k, v in val.items():
            if not _is_meaningful(v):
                continue
            if isinstance(v, dict):
                sub = ", ".join(
                    f"{sk}: {str(sv).strip()}"
                    for sk, sv in v.items()
                    if _is_meaningful(sv)
                )
                if sub:
                    parts.append(f"{k}({sub})")
            elif isinstance(v, (list, tuple)):
                sub = ", ".join(str(x).strip() for x in v if _is_meaningful(x))
                if sub:
                    parts.append(f"{k}({sub})")
            else:
                parts.append(f"{k}: {str(v).strip()}")
        return " | ".join(parts)

    if isinstance(val, (list, tuple)):
        items = [
            _format_nested_value(x) if isinstance(x, (dict, list, tuple)) else str(x).strip()
            for x in val
            if _is_meaningful(x)
        ]
        return "\n  - " + "\n  - ".join(items) if items else ""

    return str(val).strip()


def _format_doc_body(doc: dict) -> str:
    if isinstance(doc.get("content"), str) and doc["content"].strip():
        return doc["content"].strip()

    category = str(doc.get("분류") or "").strip()
    lines: list[str] = []

    if category == "도구형":
        ordered_keys = ["분류", "등급", "식별 코드", "도구 유형", "사용 방법 및 효과"]
    else:
        ordered_keys = [
            "분류",
            "등급",
            "식별 코드",
            "작업 중 피해량",
            "탈출 여부",
            "클리포트 카운터",
            "최대 E-Box",
            "작업 효율",
            "탈출 시 방어 유형",
            "환상체 관리 방법",
            "장비",
        ]

    seen_keys = set()

    for key in ordered_keys:
        if key in SKIP_CONTEXT_KEYS or key not in doc:
            continue
        seen_keys.add(key)
        val = doc.get(key)
        if not _is_meaningful(val):
            continue

        if isinstance(val, dict):
            lines.append(f"- {key}:")
            for sub_k, sub_v in val.items():
                if not _is_meaningful(sub_v):
                    continue
                formatted_sub = _format_nested_value(sub_v)
                if formatted_sub:
                    lines.append(f"  - {sub_k}: {formatted_sub}")
        elif isinstance(val, (list, tuple)):
            lines.append(f"- {key}:")
            for item in val:
                if not _is_meaningful(item):
                    continue
                formatted_item = _format_nested_value(item)
                if formatted_item:
                    lines.append(f"  - {formatted_item.lstrip()}")
        else:
            lines.append(f"- {key}: {str(val).strip()}")

    for key, val in doc.items():
        if key in SKIP_CONTEXT_KEYS or key in seen_keys or not _is_meaningful(val):
            continue
        formatted = _format_nested_value(val)
        if formatted:
            lines.append(f"- {key}: {formatted}")

    return "\n".join(lines)


def build_reference_context(retrieval_results):
    reference_parts = []
    for rank, result in enumerate(retrieval_results, start=1):
        doc = result["document"]
        doc_id = doc.get("id") or f"{doc.get('등급', '정보 없음')}_{doc.get('식별 코드', '정보 없음')}_{rank}"
        title = doc.get("환상체 이름") or doc.get("title") or "(이름 없음)"
        source = doc.get("출처_URL") or doc.get("source") or "(출처 없음)"
        content = _format_doc_body(doc)

        reference_part = (
            f"[참고 문서 {rank}]\n"
            f"문서 ID: {doc_id}\n"
            f"환상체 이름: {title}\n"
            f"출처: {source}\n"
            f"{content}"
        )
        reference_parts.append(reference_part)

    return "\n\n".join(reference_parts)


@asynccontextmanager
async def lifespan(app: FastAPI):
    print("=== RAG 웹 챗봇 초기화 ===")
    gemini_client = create_gemini_client()
    with open(DOC_PATH, "r", encoding="utf-8") as f:
        documents = json.load(f)
    print("불러온 지식 문서 수: ", len(documents))
    doc_index = load_or_create_doc_index(gemini_client, documents)

    app.state.gemini_client = gemini_client
    app.state.doc_index = doc_index
    print("사용할 문서 인덱스 수: ", len(doc_index))

    print("=== RAG 웹 챗봇 초기화 완료 ===")
    yield
    print("=== RAG 웹 챗봇 서버 종료 ===")


app = FastAPI(title="RAG Web Chatbot", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
app.mount("/data", StaticFiles(directory=DOC_PATH.parent), name="data")


@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.post("/ask")
def ask(request: QuestionRequest):
    print("\n[서버] POST /ask 요청을 받았습니다.")
    question = request.question.strip()
    if question == "":
        raise HTTPException(status_code=400, detail="질문을 입력하세요")
    gemini_client = app.state.gemini_client
    doc_index = app.state.doc_index
    print("\n==========================")
    print("사용자 질문 : ", question)

    retrieval_results = retrieve_docs_by_embedding(gemini_client, doc_index, question, top_k=TOP_K)
    filtered_results = filter_results_by_similarity(retrieval_results, MIN_SIMILARITY)

    if len(filtered_results) == 0:
        print("관련 근거를 찾지 못해 생성 모델을 호출하지 않습니다.")
        return {"answer": REJECTION_MESSAGE}

    reference_context = build_reference_context(filtered_results)
    print("\n=== 생성 모델에 전달할 참고 문서 === ")
    print(reference_context)

    try:
        answer = generate_answer(gemini_client, question, reference_context)
    except RuntimeError as error:
        print("\n답변 생성 오류: ", error)
        raise HTTPException(status_code=503, detail=str(error)) from error

    print("\n=== 생성된 답변 ===")
    print(answer)

    return {"answer": answer}


def main():
    uvicorn.run(app, host="127.0.0.1", port=8011)


if __name__ == "__main__":
    main()