import json
import math
import time

from google import genai
from google.genai import types

from config import EMBEDDING_DIMENSION, EMBEDDING_MODEL_NAME, EMD_PATH


def prepare_question_for_embedding(question):
    return f"task: question answering | query: {question}"


def _stringify_usage(usage):
    if isinstance(usage, dict):
        return " / ".join(f"{k}: {v}" for k, v in usage.items() if v)
    if isinstance(usage, (list, tuple)):
        return " / ".join(str(u) for u in usage if u)
    return str(usage) if usage else ""


def prepare_document_for_embedding(document):
    doc_id = document.get("id", "")
    title = (
        document.get("title")
        or document.get("환상체 이름")
        or ""
    )
    category = document.get("분류", "")
    grade = document.get("등급", "")
    code = document.get("식별 코드", "")
    tool_type = document.get("도구 유형", "")
    usage_effect = _stringify_usage(document.get("사용 방법 및 효과", ""))
    escape = document.get("탈출 여부", "")
    qliphoth = document.get("클리포트 카운터", "")
    max_ebox = document.get("최대 E-Box", "")
    work_damage = document.get("작업 중 피해량", "")
    work_eff = document.get("작업 효율", "")
    management = document.get("환상체 관리 방법", "")
    equipment = document.get("장비", "")
    source = document.get("출처_URL") or document.get("source") or ""
    url = document.get("이미지_URL") or document.get("url") or ""

    if isinstance(work_eff, dict):
        eff_parts = []
        for w_type, stages in work_eff.items():
            if isinstance(stages, dict):
                s_str = ", ".join(f"{k}:{v}" for k, v in stages.items() if v)
                eff_parts.append(f"{w_type}({s_str})")
        work_eff = " / ".join(eff_parts)

    if isinstance(management, dict):
        management = " / ".join(f"{k}: {v}" for k, v in management.items() if v)
    elif isinstance(management, list):
        management = " / ".join(str(m) for m in management if m)

    if isinstance(equipment, dict):
        eq_parts = []
        for eq_name, eq_val in equipment.items():
            if isinstance(eq_val, dict):
                info = ", ".join(
                    f"{k}:{v}" for k, v in eq_val.items()
                    if v and not isinstance(v, dict)
                )
                if info:
                    eq_parts.append(f"{eq_name}[{info}]")
        equipment = " / ".join(eq_parts)

    return (
        f"문서 ID: {doc_id} | "
        f"분류: {category} | "
        f"제목: {title} | "
        f"등급: {grade} | "
        f"식별 코드: {code} | "
        f"도구 유형: {tool_type} | "
        f"사용 방법 및 효과: {usage_effect} | "
        f"탈출 여부: {escape} | "
        f"클리포트 카운터: {qliphoth} | "
        f"최대 E-Box: {max_ebox} | "
        f"작업 중 피해량: {work_damage} | "
        f"작업 효율: {work_eff} | "
        f"환상체 관리 방법: {management} | "
        f"장비: {equipment} | "
        f"출처: {source} | "
        f"URL: {url}"
    )


# 임의의 text(질문, 지식의 문서도 될 수 있음)를 임베딩 벡터로 변환
def create_embedding(client, text):
    result = client.models.embed_content(
        model=EMBEDDING_MODEL_NAME, contents=text,
        config=types.EmbedContentConfig(output_dimensionality=EMBEDDING_DIMENSION)
    )
    embedding = result.embeddings[0].values
    return embedding


# return값에 해당하는 doc_index는
# prepare_document_for_embedding에서 추출한 특정 지식(문서)의 특정 내용과
# 그것을 EMBEDDING_MODEL로 임베딩한 벡터의 정보가 들어가 있다.
def create_document_index(client, docs):
    doc_index = []
    print("\n=== 문서 임베딩 생성 ===")
    for index, doc in enumerate(docs, start=1):
        doc_id = (
            doc.get("id")
            or f"{doc.get('등급', 'none')}_{doc.get('식별 코드', 'none')}_{index}"
        )
        title = doc.get("title") or doc.get("환상체 이름") or "(제목 없음)"
        doc_text = prepare_document_for_embedding(doc)
        print(f"{index}/{len(docs)} {doc_id} / {title}")
        doc_embedding = create_embedding(client, doc_text)
        doc_index.append(
            {"document": doc, "embedding": doc_embedding}
        )
        time.sleep(2)
    print("\n=== 문서 임베딩 생성 완료 ===")
    return doc_index


# doc_index를 파일로 저장한다
def save_document_index(doc_index):
    index_data = {
        "embedding_model": EMBEDDING_MODEL_NAME,
        "embedding_dimension": EMBEDDING_DIMENSION,
        "item": doc_index,
    }

    with open(EMD_PATH, "w", encoding="utf-8") as f:
        json.dump(index_data, f, ensure_ascii=False)

    print("임베딩 인덱스를 저장했습니다. ", EMD_PATH)


# 지식을 임베딩 벡터로 표현한 json을 불러오기
def load_saved_index():
    with open(EMD_PATH, "r", encoding="utf-8") as f:
        index_data = json.load(f)
    return index_data


def load_or_create_doc_index(client, docs):
    if EMD_PATH.exists():  # 임베딩 벡터 파일이 있는경우
        print("저장된 임베딩 인덱스를 발견했습니다.")
        index_data = load_saved_index()
        # 현재 소스코드의 EMBEDDING_MODEL_NAME이나 EMBEDDING_DIMENSION이 다를경우
        # 사용자에게 경고를 주거나, 다시 생성할 수 있다.
        return index_data["item"]
    doc_index = create_document_index(client, docs)
    save_document_index(doc_index)
    return doc_index