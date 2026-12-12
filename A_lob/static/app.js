const askForm = document.getElementById("askForm");
const questionInput = document.getElementById("questionInput");
const submitBtn = document.getElementById("submitBtn");
const statusText = document.getElementById("statusText");
const answerBox = document.getElementById("answerBox");
const angelaImg = document.getElementById("angelaImg");

const ANGELA_IMAGES = {
  default: "/data/images/Angela/angela_default.png",
  thinking: "/data/images/Angela/angela_thinking.png",
  warning: "/data/images/Angela/angela_warning.png",
};

function setAngelaImage(state) {
  if (!angelaImg) return;
  angelaImg.src = ANGELA_IMAGES[state] || ANGELA_IMAGES.default;
}

askForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const question = questionInput.value.trim();
  if (!question) return;

  submitBtn.disabled = true;
  statusText.textContent = "응답을 불러오는 중입니다...";
  setAngelaImage("thinking");

  try {
    const response = await fetch("/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }),
    });

    if (!response.ok) {
      throw new Error(`서버 오류 (${response.status})`);
    }

    const data = await response.json();
    const answer = data.answer || "표시할 내용이 없습니다.";

    answerBox.textContent = answer;
    answerBox.scrollTop = 0;
    statusText.textContent = "응답을 받았습니다.";

    if (answer.includes("ALEPH") || answer.includes("탈출")) {
      setAngelaImage("warning");
    } else {
      setAngelaImage("default");
    }
  } catch (err) {
    statusText.textContent = "오류가 발생했습니다.";
    answerBox.textContent = `요청 처리 중 문제가 발생했습니다: ${err.message}`;
    answerBox.scrollTop = 0;
    setAngelaImage("warning");
  } finally {
    submitBtn.disabled = false;
  }
});