import { useEffect, useMemo, useState } from "react";
import { ApiError, type PipelineApi } from "./api";
import { ErrorNotice, JsonDetails } from "./components";
import type {
  ApiReadinessResponse,
  ArtifactEntry,
  ArtifactInspection,
  BackendOperation,
  LineageGraph,
  LineageTraversal,
  OperationType,
} from "./types";

const operationStorageKey = "kri.m18.operation-ids.v1";
const terminal = new Set(["succeeded", "failed", "cancelled", "timed_out"]);

function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return `${error.operation}: ${error.code} — ${error.message}`;
  return error instanceof Error ? error.message : "Unknown operation failure";
}

function storedOperationIds(): string[] {
  try {
    const value: unknown = JSON.parse(window.localStorage.getItem(operationStorageKey) ?? "[]");
    return Array.isArray(value) ? value.filter((item): item is string => typeof item === "string") : [];
  } catch {
    return [];
  }
}

function rememberOperation(id: string): void {
  const ids = [id, ...storedOperationIds().filter((item) => item !== id)].slice(0, 50);
  window.localStorage.setItem(operationStorageKey, JSON.stringify(ids));
}

function operationLabel(type: OperationType): string {
  if (type === "quality_evaluation") return "Paired quality evaluation";
  if (type === "effectiveness_evaluation") return "Recommendation effectiveness";
  return "Qwen3 inference + validation";
}

export function M18Workspace({ client }: { client: PipelineApi }) {
  const [readiness, setReadiness] = useState<ApiReadinessResponse>();
  const [operationType, setOperationType] = useState<OperationType>("inference");
  const [operationId, setOperationId] = useState(`m18-${Date.now()}`);
  const [operationInput, setOperationInput] = useState("{}");
  const [operations, setOperations] = useState<BackendOperation[]>([]);
  const [artifactType, setArtifactType] = useState("");
  const [artifacts, setArtifacts] = useState<ArtifactEntry[]>([]);
  const [selectedKey, setSelectedKey] = useState("");
  const [inspection, setInspection] = useState<ArtifactInspection>();
  const [lineage, setLineage] = useState<LineageGraph>();
  const [traversal, setTraversal] = useState<LineageTraversal>();
  const [busy, setBusy] = useState<string>();
  const [error, setError] = useState<string>();

  const active = useMemo(
    () => operations.filter((item) => !terminal.has(item.status)),
    [operations],
  );

  async function perform(key: string, action: () => Promise<void>) {
    setBusy(key);
    setError(undefined);
    try {
      await action();
    } catch (reason) {
      setError(errorMessage(reason));
    } finally {
      setBusy(undefined);
    }
  }

  async function refreshOperations() {
    const page = await client.listOperations();
    setOperations(page.operations);
  }

  useEffect(() => {
    const ids = storedOperationIds();
    if (!ids.length) return;
    let live = true;
    void Promise.all(ids.map((id) => client.getOperation(id).catch(() => undefined))).then((items) => {
      if (live) setOperations(items.filter((item): item is BackendOperation => Boolean(item)));
    });
    return () => { live = false; };
  }, [client]);

  useEffect(() => {
    if (!active.length) return;
    const timer = window.setInterval(() => {
      void Promise.all(active.map((item) => client.getOperation(item.operation_id)))
        .then((updates) => setOperations((current) => current.map((item) => updates.find((update) => update.operation_id === item.operation_id) ?? item)))
        .catch((reason: unknown) => setError(errorMessage(reason)));
    }, 2_000);
    return () => window.clearInterval(timer);
  }, [active, client]);

  return (
    <section className="m18" aria-labelledby="operations-title">
      <div className="panel-title final-title">
        <div><p className="eyebrow">Accepted backend workspace</p><h2 id="operations-title">Operations, validation & lineage</h2></div>
        <span className="version-badge">UI 0.2 · API v1</span>
      </div>
      <ErrorNotice message={error} />
      <div className="m18-grid">
        <article className="card service-card">
          <h3>Dependency readiness</h3>
          <button className="secondary" disabled={Boolean(busy)} onClick={() => perform("readiness", async () => setReadiness(await client.readiness()))}>Check all dependencies</button>
          {readiness && <div className="readiness-list" aria-live="polite">{readiness.checks.map((check) => <div key={check.name} className={`readiness ${check.status}`}><strong>{check.name}</strong><span>{check.status}</span><small>{check.message}</small></div>)}</div>}
        </article>

        <article className="card operation-card">
          <h3>Durable backend operation</h3>
          <p className="hint">The browser submits an accepted contract and tracks its backend operation ID across refreshes. Validation and calculations remain server-side.</p>
          <div className="form-grid">
            <label className="field"><span>Workflow</span><select aria-label="Operation type" value={operationType} onChange={(event) => setOperationType(event.target.value as OperationType)}><option value="inference">Qwen3 inference + validation</option><option value="quality_evaluation">Paired quality evaluation</option><option value="effectiveness_evaluation">Recommendation effectiveness</option></select></label>
            <label className="field"><span>Operation ID</span><input aria-label="Operation ID" value={operationId} onChange={(event) => setOperationId(event.target.value)} /></label>
          </div>
          <label className="field"><span>Versioned request JSON</span><textarea aria-label="Operation request JSON" rows={8} value={operationInput} onChange={(event) => setOperationInput(event.target.value)} /></label>
          <div className="actions">
            <button disabled={Boolean(busy) || !operationId} onClick={() => perform("submit", async () => { const parsed: unknown = JSON.parse(operationInput); if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) throw new Error("Operation request must be a JSON object"); const created = await client.submitOperation(operationType, operationId, parsed as Record<string, unknown>, 900); rememberOperation(created.operation_id); setOperations((current) => [created, ...current.filter((item) => item.operation_id !== created.operation_id)]); })}>Submit {operationLabel(operationType)}</button>
            <button className="secondary" disabled={Boolean(busy)} onClick={() => perform("operations", refreshOperations)}>Refresh operations</button>
          </div>
          <div className="operation-list">{operations.map((item) => <article className={`operation ${item.status}`} key={item.operation_id}><div><strong>{item.operation_id}</strong><span className={`pill ${item.status}`}>{item.status}</span></div><p>{item.progress.completed}/{item.progress.total} · {item.progress.message}</p><small>Created {item.created_at} · revision {item.revision} · recoveries {item.recovery_count}</small>{item.failure && <p className="operation-failure">{item.failure.code}: {item.failure.message} · retry only after correcting the request or dependency and use a new operation ID</p>}{item.result && <p className="operation-result">Validated artifact: {item.result.artifact_type}/{item.result.artifact_id}</p>}{!terminal.has(item.status) && <button className="warning" onClick={() => perform("cancel", async () => { const changed = await client.cancelOperation(item.operation_id); setOperations((current) => current.map((entry) => entry.operation_id === changed.operation_id ? changed : entry)); })}>Request cancellation</button>}<JsonDetails label="Raw operation" value={item} /></article>)}</div>
        </article>

        <article className="card history-card">
          <h3>Immutable artifact history</h3>
          <div className="form-grid"><label className="field"><span>Artifact type (optional)</span><input aria-label="Artifact type" value={artifactType} onChange={(event) => setArtifactType(event.target.value)} placeholder="inference" /></label><label className="field"><span>Artifact key</span><input aria-label="Artifact key" value={selectedKey} onChange={(event) => setSelectedKey(event.target.value)} /></label></div>
          <div className="actions"><button disabled={Boolean(busy)} onClick={() => perform("artifacts", async () => setArtifacts((await client.listArtifacts(artifactType || undefined)).entries))}>List artifacts</button><button className="secondary" disabled={Boolean(busy) || !selectedKey} onClick={() => perform("inspect", async () => setInspection(await client.inspectArtifact(selectedKey)))}>Inspect exact artifact</button></div>
          <div className="artifact-list">{artifacts.map((item) => <button className="artifact-row" key={item.artifact_key} onClick={() => setSelectedKey(item.artifact_key)}><span>{item.artifact_type}</span><strong>{item.artifact_id}</strong><small className={item.validation_status}>{item.validation_status}</small></button>)}</div>
          {inspection && <><p className={`evidence-class ${inspection.entry.validation_status}`}>Immutable {inspection.entry.artifact_type} · {inspection.entry.validation_status} · sha256 {inspection.entry.content_sha256}</p><JsonDetails label="Artifact content and provenance" value={inspection} /></>}
        </article>

        <article className="card lineage-card">
          <h3>Lineage navigation</h3>
          <div className="actions"><button disabled={Boolean(busy)} onClick={() => perform("lineage", async () => setLineage(await client.getLineage()))}>Load graph status</button><button className="secondary" disabled={Boolean(busy) || !selectedKey} onClick={() => perform("ancestors", async () => setTraversal(await client.traverseLineage(selectedKey, "ancestors")))}>Show ancestors</button><button className="secondary" disabled={Boolean(busy) || !selectedKey} onClick={() => perform("descendants", async () => setTraversal(await client.traverseLineage(selectedKey, "descendants")))}>Show descendants</button></div>
          {lineage && <div className="summary-grid"><span><strong>{lineage.node_keys.length}</strong> artifacts</span><span><strong>{lineage.edges.length}</strong> links</span><span><strong>{lineage.issues.length}</strong> declared issues</span></div>}
          {traversal && <ol className="lineage-list">{traversal.node_keys.map((key) => <li key={key}><button onClick={() => setSelectedKey(key)}>{key}</button></li>)}</ol>}
          {lineage && <JsonDetails label="Raw lineage graph" value={lineage} />}
        </article>
      </div>
      {busy && <div className="busy" role="status">Running {busy}…</div>}
    </section>
  );
}
