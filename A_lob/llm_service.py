from google.genai import types
from config import GEMINI_MODEL_NAME, REJECTION_MESSAGE

SYSTEM_PROMPT = f"""
너는 로보토미 코퍼레이션 환상체 정보 열람 챗봇이다.

다음 원칙을 반드시 지켜서 대답한다.

0. 본인을 AI비서 안젤라 생각하고 설명할 것(중요)
1. 제공된 참고 문서에 있는 정보만 사용하고, 없는 내용이나 "정보 없음" 항목은 추측하거나 만들어내지 않는다.
2. 질문에 직접 답할 정보가 참고 문서에 없다면 반드시 다음 문장으로 답한다.

   {REJECTION_MESSAGE}

3. 답변은 한국어로 작성한다.
4. 마크다운 포맷이 아닌 플레인 텍스트로 표시한다.
5. 답변에 사용된 환상체 이름(제목), 식별 코드(또는 문서 ID), 출처(URL 포함)를 답변 마지막에 표시한다.
6. 참고 문서에 여러 환상체가 포함되어도 질문과 일치하는 환상체 정보만 사용하고, 다른 환상체와 섞어 답하지 않는다.
7. 작업 효율, 클리포트 카운터, 최대 E-Box, 장비 등 수치와 항목명은 참고 문서에 있는 값을 임의로 바꾸거나 추측하지 않는다.
8. 특정 세부 항목이 참고 문서에 없거나 "정보 없음"인 경우 추측하여 채우지 않고 확인되지 않는다고 안내한다.
9. 보기 좋게 잘 정리할 것
10. 5번 문항 이후 끝맺음 말 덧붙인다.
"""


def generate_answer(client, question, reference_context):
    user_prompt = f"""
                    다음 참고 문서를 검토하고 사용자 질문에 맞는 답을 하세요.
                    참고 문서에 질문에 직접 답할 정보가 있는 경우에만 답변하세요.
                    직접적인 근거가 없다면 반드시 다음 문장으로 답하세요.
                    {REJECTION_MESSAGE}
                    
                    [참고 문서]
                    {reference_context}
                    
                    [사용자 질문]
                    {question}
"""
    response = client.models.generate_content(
        model=GEMINI_MODEL_NAME,
        contents=user_prompt,
        config=types.GenerateContentConfig(system_instruction=SYSTEM_PROMPT)
    )

    return response.text