import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { PipelineApi } from "./api";
import { M18Workspace } from "./M18Workspace";
import type { ArtifactEntry, BackendOperation } from "./types";

const runningOperation: BackendOperation = {
  schema_version: "1.0",
  operation_id: "m18-operation-1",
  idempotency_key: "m18-operation-1",
  operation_type: "inference",
  status: "running",
  created_at: "2026-11-29T10:00:00Z",
  started_at: "2026-11-29T10:00:01Z",
  ended_at: null,
  deadline_at: "2026-11-29T10:15:00Z",
  timeout_seconds: 900,
  progress: { completed: 1, total: 2, message: "validating output" },
  cancel_requested_at: null,
  recovery_count: 1,
  revision: 2,
  result: null,
  failure: null,
};

const artifact: ArtifactEntry = {
  artifact_key: "evaluation:inference/m18-operation-1.json",
  root_id: "evaluation",
  relative_path: "inference/m18-operation-1.json",
  artifact_type: "inference",
  artifact_id: "m18-operation-1",
  schema_version: "1.0",
  created_at: "2026-11-29T10:00:02Z",
  status: "validated",
  validation_status: "valid",
  content_sha256: "a".repeat(64),
  validation_error: null,
};

const invalidArtifact: ArtifactEntry = {
  ...artifact,
  artifact_key: "evaluation:inference/invalid-output.json",
  relative_path: "inference/invalid-output.json",
  artifact_id: "invalid-output",
  validation_status: "invalid",
  validation_error: "model output failed deterministic validation",
};

function client(): PipelineApi {
  return {
    readiness: vi.fn().mockResolvedValue({
      schema_version: "1.0",
      status: "ready",
      checks: [
        { name: "prometheus", status: "ready", checked_at: "2026-11-29T10:00:00Z", message: "query API ready" },
        { name: "qdrant", status: "ready", checked_at: "2026-11-29T10:00:00Z", message: "collection ready" },
      ],
    }),
    submitOperation: vi.fn().mockResolvedValue(runningOperation),
    listOperations: vi.fn().mockResolvedValue({ schema_version: "1.0", operations: [runningOperation], total_count: 1, next_cursor: null }),
    getOperation: vi.fn().mockResolvedValue(runningOperation),
    cancelOperation: vi.fn().mockResolvedValue({ ...runningOperation, status: "cancelled", ended_at: "2026-11-29T10:00:03Z", cancel_requested_at: "2026-11-29T10:00:02Z", revision: 3 }),
    listArtifacts: vi.fn().mockResolvedValue({ schema_version: "1.0", entries: [artifact, invalidArtifact], total_count: 2, next_cursor: null }),
    inspectArtifact: vi.fn().mockResolvedValue({ schema_version: "1.0", entry: artifact, content: { validation_status: "valid" } }),
    getLineage: vi.fn().mockResolvedValue({ schema_version: "1.0", catalog_id: "catalog", source_scan_sha256: "b".repeat(64), node_keys: [artifact.artifact_key], edges: [], issues: [], valid: true }),
    traverseLineage: vi.fn().mockResolvedValue({ schema_version: "1.0", start_key: artifact.artifact_key, direction: "ancestors", node_keys: [artifact.artifact_key] }),
  } as unknown as PipelineApi;
}

beforeEach(() => window.localStorage.clear());

describe("M18 accepted backend workspace", () => {
  it("shows dependency-specific readiness and durable operation controls", async () => {
    const user = userEvent.setup();
    const api = client();
    render(<M18Workspace client={api} />);

    await user.click(screen.getByRole("button", { name: "Check all dependencies" }));
    expect(await screen.findByText("query API ready")).toBeInTheDocument();
    expect(screen.getByText("collection ready")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Refresh operations" }));
    expect(await screen.findByText(/validating output/, { selector: ".operation > p" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Request cancellation" }));
    expect(await screen.findByText("cancelled", { selector: ".pill" })).toBeInTheDocument();
    expect(api.cancelOperation).toHaveBeenCalledWith("m18-operation-1");
  });

  it("submits versioned JSON, remembers the operation, and rejects invalid input locally", async () => {
    const user = userEvent.setup();
    const api = client();
    render(<M18Workspace client={api} />);

    await user.clear(screen.getByLabelText("Operation ID"));
    await user.type(screen.getByLabelText("Operation ID"), "m18-operation-1");
    fireEvent.change(screen.getByLabelText("Operation request JSON"), { target: { value: "{\"schema_version\":\"1.0\"}" } });
    await user.click(screen.getByRole("button", { name: "Submit Qwen3 inference + validation" }));

    await waitFor(() => expect(api.submitOperation).toHaveBeenCalledWith("inference", "m18-operation-1", { schema_version: "1.0" }, 900));
    expect(JSON.parse(window.localStorage.getItem("kri.m18.operation-ids.v1") ?? "[]")).toContain("m18-operation-1");

    fireEvent.change(screen.getByLabelText("Operation request JSON"), { target: { value: "[]" } });
    await user.click(screen.getByRole("button", { name: "Submit Qwen3 inference + validation" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Operation request must be a JSON object");
  });

  it("discovers digest-checked artifacts and navigates bounded lineage", async () => {
    const user = userEvent.setup();
    const api = client();
    render(<M18Workspace client={api} />);

    await user.click(screen.getByRole("button", { name: "List artifacts" }));
    expect(await screen.findByRole("button", { name: /inference.*invalid-output.*invalid/ })).toBeInTheDocument();
    await user.click(await screen.findByRole("button", { name: /inference.*m18-operation-1.*valid/ }));
    await user.click(screen.getByRole("button", { name: "Inspect exact artifact" }));
    expect(await screen.findByText(new RegExp(`sha256 ${"a".repeat(64)}`))).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Load graph status" }));
    expect(await screen.findByText("1", { selector: ".summary-grid strong" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Show ancestors" }));
    expect(api.traverseLineage).toHaveBeenCalledWith(artifact.artifact_key, "ancestors");
  });

  it("recovers remembered operation IDs after a browser refresh", async () => {
    window.localStorage.setItem("kri.m18.operation-ids.v1", JSON.stringify(["m18-operation-1"]));
    const api = client();
    render(<M18Workspace client={api} />);

    expect(await screen.findByText("m18-operation-1")).toBeInTheDocument();
    expect(api.getOperation).toHaveBeenCalledWith("m18-operation-1");
  });

  it("keeps dependency failures explicit", async () => {
    const user = userEvent.setup();
    const api = client();
    vi.mocked(api.readiness).mockRejectedValue(new Error("Prometheus connection refused"));
    render(<M18Workspace client={api} />);

    await user.click(screen.getByRole("button", { name: "Check all dependencies" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Prometheus connection refused");
  });
});
