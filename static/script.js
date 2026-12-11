function appendTraceStep(traceList, step) {
  const div = document.createElement("div");
  const isTool = step.type === "tool_call" || step.type === "tool_result";
  div.className = `trace-item ${isTool ? "tool" : ""}`;

  const meta = document.createElement("div");
  meta.className = "trace-meta";
  meta.textContent = `${step.agent} • ${step.type.replace("_", " ")}`;

  const content = document.createElement("div");
  content.className = "trace-content markdown-body";
  content.innerHTML = marked.parse(step.content || "");

  div.appendChild(meta);
  div.appendChild(content);
  traceList.appendChild(div);
  div.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

async function runConsult() {
  const input = document.getElementById("symptoms");
  const btn = document.getElementById("submitBtn");
  const status = document.getElementById("statusText");
  const results = document.getElementById("results");
  const reportCard = document.getElementById("reportCard");
  const finalReport = document.getElementById("finalReport");
  const traceCard = document.getElementById("traceCard");
  const traceList = document.getElementById("traceList");
  const stepCount = document.getElementById("stepCount");

  const symptoms = input.value.trim();
  if (!symptoms) {
    status.textContent = "Please enter your symptoms first.";
    return;
  }

  btn.disabled = true;
  status.textContent = "Starting multi-agent triage...";
  traceList.innerHTML = "";
  finalReport.innerHTML = "";
  stepCount.textContent = "0 steps";
  reportCard.classList.add("hidden");
  results.classList.remove("hidden");
  traceCard.open = true;

  let steps = 0;

  try {
    const res = await fetch("/api/consult/stream", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ symptoms }),
    });

    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || "Consultation failed.");
    }

    const reader = res.body.getReader();
    const decoder = new TextDecoder("utf-8");
    let buffer = "";

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const parts = buffer.split("\n\n");
      buffer = parts.pop();

      for (const part of parts) {
        const line = part.trim();
        if (!line.startsWith("data:")) continue;

        const payload = JSON.parse(line.slice(5).trim());

        if (payload.event === "status") {
          status.textContent = payload.data;
        } else if (payload.event === "trace") {
          steps += 1;
          stepCount.textContent = `${steps} ${steps === 1 ? "step" : "steps"}`;
          appendTraceStep(traceList, payload.data);
        } else if (payload.event === "final") {
          finalReport.innerHTML = marked.parse(payload.data || "No report generated.");
          reportCard.classList.remove("hidden");
          traceCard.open = false;
          status.textContent = "Triage complete.";
          reportCard.scrollIntoView({ behavior: "smooth", block: "start" });
        } else if (payload.event === "error") {
          throw new Error(payload.data);
        }
      }
    }
  } catch (err) {
    status.textContent = `Error: ${err.message}`;
  } finally {
    btn.disabled = false;
  }
}