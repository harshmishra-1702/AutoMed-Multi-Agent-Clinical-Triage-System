async function runConsult() {
  const input = document.getElementById("symptoms");
  const btn = document.getElementById("submitBtn");
  const status = document.getElementById("statusText");
  const results = document.getElementById("results");
  const finalReport = document.getElementById("finalReport");
  const traceList = document.getElementById("traceList");
  const stepCount = document.getElementById("stepCount");

  const symptoms = input.value.trim();
  if (!symptoms) {
    status.textContent = "Please enter your symptoms first.";
    return;
  }

  btn.disabled = true;
  status.textContent = "Agents are collaborating & querying OpenFDA + PubMed...";
  results.classList.add("hidden");

  try {
    const res = await fetch("/api/consult", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ symptoms }),
    });

    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || "Consultation failed.");
    }

    const data = await res.json();

    // Render final Markdown report
    finalReport.innerHTML = marked.parse(data.final_report || "No report generated.");

    // Render expandable agent collaboration trace
    traceList.innerHTML = "";
    stepCount.textContent = `${data.trace.length} steps`;

    data.trace.forEach((step) => {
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
    });

    results.classList.remove("hidden");
    status.textContent = "Triage complete.";
  } catch (err) {
    status.textContent = `Error: ${err.message}`;
  } finally {
    btn.disabled = false;
  }
}