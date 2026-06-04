const form = document.querySelector("#receiptForm");
const imageInput = document.querySelector("#imageInput");
const expectedAmount = document.querySelector("#expectedAmount");
const orderId = document.querySelector("#orderId");
const preview = document.querySelector("#receiptPreview");
const decision = document.querySelector("#decision");
const replyMessage = document.querySelector("#replyMessage");
const traceList = document.querySelector("#traceList");
const fieldsGrid = document.querySelector("#fieldsGrid");
const confidenceGrid = document.querySelector("#confidenceGrid");
const summaryGrid = document.querySelector("#summaryGrid");
const providerStatus = document.querySelector("#providerStatus");
const rawText = document.querySelector("#rawText");
const parsedPreviewGrid = document.querySelector("#parsedPreviewGrid");

async function boot() {
  await loadHealth();
  await loadSummary();
}

async function loadHealth() {
  const response = await fetch("/health");
  const data = await response.json();
  renderDefinitionList(
    providerStatus,
    {
      Active: data.provider.active_provider,
      Model: shortenModelName(data.provider.model_name),
      Tools: data.provider.tool_use_mode,
      Vision: data.provider.vision_supported ? "supported" : "not supported",
      Sheets: data.sheets_connectivity_status,
    },
    {
      Model: data.provider.model_name,
    },
  );
}

async function loadSummary() {
  const response = await fetch("/summary");
  const data = await response.json();
  renderDefinitionList(summaryGrid, {
    Confirmed: data.total_confirmed_today,
    Flagged: data.total_flagged_today,
    "Flag reasons": data.flagged_transactions.map((item) => item.reason).filter(Boolean).join(", ") || "none",
  });
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const formData = new FormData(form);
  await previewOcr(copyImageOnlyFormData(formData));
  await processReceipt(formData);
});

imageInput.addEventListener("change", () => {
  const file = imageInput.files[0];
  if (!file) return;
  preview.src = URL.createObjectURL(file);
});

document.querySelectorAll("[data-sample]").forEach((button) => {
  button.addEventListener("click", async () => {
    const sample = button.dataset.sample;
    expectedAmount.value = button.dataset.amount;
    orderId.value = button.dataset.order;
    preview.src = `/samples/${sample}`;

    const sampleResponse = await fetch(`/samples/${sample}`);
    const blob = await sampleResponse.blob();
    const file = new File([blob], sample, { type: blob.type || "image/jpeg" });
    const formData = new FormData();
    formData.append("image", file);
    formData.append("expected_amount", expectedAmount.value);
    formData.append("order_id", orderId.value);
    await previewOcr(copyImageOnlyFormData(formData));
    await processReceipt(formData);
  });
});

async function previewOcr(formData) {
  rawText.textContent = "Reading OCR text...";
  const response = await fetch("/ocr-preview", {
    method: "POST",
    body: formData,
  });
  const data = await response.json();
  rawText.textContent = data.raw_text || "No text detected by OCR.";
  renderDefinitionList(parsedPreviewGrid, {
    Engine: data.ocr_engine,
    "Vision fallback": data.fallback_used ? "used" : "not used",
    "Fallback status": data.fallback_status || "not attempted",
    "Fallback error": data.fallback_error || "none",
    ...data.parsed_fields,
    Verdict: data.confidence_scores.verdict,
    Composite: data.confidence_scores.composite,
    "Fallback fields": data.fallback_used ? JSON.stringify(data.fallback_fields) : "none",
    "Fallback verdict": data.fallback_confidence_scores.verdict || "none",
    "Fallback raw text": data.fallback_raw_response_text || "none",
  });
}

async function processReceipt(formData) {
  setPending();
  const response = await fetch("/process", {
    method: "POST",
    body: formData,
  });
  const data = await response.json();
  renderResult(data);
  await loadSummary();
}

function setPending() {
  decision.textContent = "Processing";
  decision.className = "decision pending";
  replyMessage.textContent = "Reading receipt and validating payment...";
}

function renderResult(data) {
  decision.textContent = data.decision.replaceAll("_", " ");
  decision.className = `decision ${data.decision}`;
  replyMessage.textContent = data.reply_message;

  traceList.innerHTML = "";
  data.decision_trace.forEach((line) => {
    const item = document.createElement("li");
    item.textContent = line;
    traceList.appendChild(item);
  });

  renderDefinitionList(fieldsGrid, data.extracted_fields);
  renderDefinitionList(confidenceGrid, {
    Verdict: data.confidence_scores.verdict,
    Composite: data.confidence_scores.composite,
    "Low fields": data.confidence_scores.low_confidence_fields.join(", ") || "none",
    "HITL message": data.confidence_scores.hitl_message || "none",
    Engine: data.ocr.engine,
    "Fallback used": data.ocr.fallback_used ? "yes" : "no",
    "Fallback reason": data.ocr.fallback_reason || "none",
  });
}

function renderDefinitionList(node, values, titles = {}) {
  node.innerHTML = "";
  Object.entries(values).forEach(([key, value]) => {
    const term = document.createElement("dt");
    const description = document.createElement("dd");
    term.textContent = titleize(key);
    description.textContent = value;
    if (titles[key]) description.title = titles[key];
    node.append(term, description);
  });
}

function copyImageOnlyFormData(source) {
  const imageOnly = new FormData();
  imageOnly.append("image", source.get("image"));
  return imageOnly;
}

function titleize(value) {
  return String(value).replaceAll("_", " ");
}

function shortenModelName(value) {
  const text = String(value);
  if (text.length <= 36) return text;
  return `${text.slice(0, 18)}...${text.slice(-14)}`;
}

boot();
