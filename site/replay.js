const byId = (id) => document.getElementById(id);
const create = (tag, value) => Object.assign(document.createElement(tag), { textContent: value });

const names = {
  incident_opened: "Incident opened",
  proposal_created: "Rollback proposed",
  decision_recorded: "Operator decision",
  rollback_started: "Rollback started",
  rollback_recorded: "Rollback receipt",
  approval_expired: "Approval expired",
  diagnosis_escalated: "Diagnosis escalated",
  rollback_conflict: "Rollback conflict",
  revision_changed_after_rollback: "Revision changed after rollback",
};

function eventName(step) {
  if (step.stage === "verification_recorded") return `Recovery check ${step.batch_number}`;
  if (step.stage === "retrieval") return `Retrieval · ${step.probe_id}`;
  if (step.stage === "probe") return `Quality probe · ${step.probe_id}`;
  return names[step.stage] ?? "Recorded event";
}

function answerCard(title, answer) {
  const group = document.createElement("div");
  const body = document.createElement("dd");
  body.append(create("strong", `${answer.answer_days} days`));
  body.append(create("code", answer.source_id), create("p", answer.served_revision));
  group.append(create("dt", title), body);
  return group;
}

function render(replay) {
  const { trace, answer_comparison: answers } = replay;
  byId("mode").textContent = replay.mode === "live" ? "Live-model capture" : "Fixture preview";
  byId("summary").textContent = `Incident ${trace.incident_id} · ${trace.status} · Run ${replay.run_id}`;
  byId("question").textContent = answers.question;
  byId("comparison").append(answerCard("Before rollback", answers.before), answerCard("After rollback", answers.after));

  let current = -1;
  const buttons = trace.steps.map((step, index) => {
    const item = document.createElement("li");
    const button = create("button", eventName(step));
    button.type = "button";
    button.addEventListener("click", () => select(index));
    item.append(button);
    byId("events").append(item);
    return button;
  });

  function select(index) {
    if (!buttons[index]) return;
    if (current >= 0) buttons[current].removeAttribute("aria-current");
    current = index;
    buttons[current].setAttribute("aria-current", "step");
    const step = trace.steps[index];
    byId("event-title").textContent = eventName(step);
    const fields = [
      ["Time (UTC)", step.occurred_at],
      ["Revision", step.revision],
      ["Rollback target", step.target_revision],
      ["Proposal", step.proposal_id],
      ["Decision", step.decision],
      ["Action receipt ID", step.stage === "rollback_recorded" ? step.action_id : undefined],
      ["Action ID", step.stage !== "rollback_recorded" ? step.action_id : undefined],
      ["Evidence ID", step.evidence_id],
      ["Cited evidence", step.evidence_ids],
      ["Request ID", step.request_id],
      ["Retrieved snapshot", step.snapshot],
      ["Source ID", step.source_id],
      ["Cause", step.cause],
      ["Outcome", typeof step.passed === "boolean" ? (step.passed ? "Passed" : "Failed") : undefined],
      ["Correct probes", Number.isInteger(step.passed_count) ? `${step.passed_count} of 10` : undefined],
    ];
    const list = byId("event-fields");
    list.replaceChildren();
    for (const [label, value] of fields) {
      if (value == null) continue;
      const detail = document.createElement("dd");
      if (Array.isArray(value)) {
        const citations = document.createElement("ul");
        for (const id of value) citations.append(create("li", id));
        detail.append(citations);
      } else {
        detail.textContent = value;
      }
      list.append(create("dt", label), detail);
    }
    byId("previous").disabled = index === 0;
    byId("next").disabled = index === buttons.length - 1;
    byId("next").onclick = () => select(index + 1);
    byId("previous").onclick = () => select(index - 1);
  }

  byId("content").hidden = false;
  select(Math.max(0, trace.steps.findIndex((step) => step.stage === "incident_opened")));
}

async function loadReplay() {
  const live = await fetch("./run.json", { cache: "no-store" });
  const fixture = live.status === 404;
  const response = fixture ? await fetch("./fixture.json") : live;
  if (!response.ok) throw new Error("Capture unavailable");
  const replay = await response.json();
  if (replay.schema_version !== 1 || replay.mode !== (fixture ? "fixture" : "live")
      || !Array.isArray(replay.trace?.steps) || replay.trace.steps.length === 0) {
    throw new Error("Capture is invalid");
  }
  render(replay);
}

loadReplay().catch(() => {
  byId("mode").textContent = "Replay unavailable";
});
