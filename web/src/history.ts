import type { PipelineApi } from "./api";
import type {
  AnalysisReport,
  ArtifactEntry,
  InferenceRunArtifact,
  ObservationSnapshot,
  OperationalEvidencePackage,
} from "./types";

export type HistoricalResult = {
  analysis: AnalysisReport;
  artifact: InferenceRunArtifact;
  observation: ObservationSnapshot;
  evidence: OperationalEvidencePackage;
};

export async function reopenResult(client: PipelineApi, selected: ArtifactEntry | string): Promise<HistoricalResult> {
  const key = typeof selected === "string" ? selected : selected.artifact_key;
  const [graph, inference] = await Promise.all([
    client.getLineage(),
    client.inspectArtifact(key),
  ]);
  const entry = inference.entry;
  if (entry.artifact_key !== key || entry.artifact_type !== "inference" || entry.validation_status !== "valid"
    || typeof selected !== "string" && entry.content_sha256 !== selected.content_sha256) {
    throw new Error("The selected history artifact changed. Refresh History and try again.");
  }
  const parent = (child: string, relationship: string) => {
    const edges = graph.edges.filter((edge) => edge.child_key === child
      && edge.relationship === relationship && edge.validation_status === "valid");
    if (edges.length !== 1 || !edges[0].parent_key) {
      throw new Error("This result is missing a verified link to its original evidence.");
    }
    return { ...edges[0], parent_key: edges[0].parent_key };
  };
  const packageKey = parent(entry.artifact_key, "inferred_from");
  const observationKey = parent(packageKey.parent_key, "built_from_observation");
  const analysisKey = parent(packageKey.parent_key, "built_from_analysis");
  const evidenceKey = parent(packageKey.parent_key, "built_from_evidence");
  if (parent(analysisKey.parent_key, "analyzes").parent_key !== observationKey.parent_key
    || parent(evidenceKey.parent_key, "retrieves_for").parent_key !== analysisKey.parent_key) {
    throw new Error("The history artifact points to inconsistent evidence.");
  }

  async function inspect<T>(edge: ReturnType<typeof parent>, artifactType: string): Promise<T> {
    const record = await client.inspectArtifact(edge.parent_key);
    if (record.entry.artifact_key !== edge.parent_key || record.entry.artifact_type !== artifactType
      || record.entry.validation_status !== "valid" || record.entry[`${edge.digest_kind}_sha256`] !== edge.expected_sha256) {
      throw new Error("A source artifact is unavailable or invalid.");
    }
    return record.content as T;
  }

  const artifact = (inference.content as { artifact: InferenceRunArtifact }).artifact;
  if (artifact?.run_id !== entry.artifact_id) throw new Error("The selected run identity could not be verified.");
  const [analysis, observation, evidence, input] = await Promise.all([
    inspect<AnalysisReport>(analysisKey, "analysis"),
    inspect<ObservationSnapshot>(observationKey, "observation"),
    inspect<OperationalEvidencePackage>(evidenceKey, "operational_evidence"),
    inspect<{ package_sha256: string; package: { package_id: string; analysis_id: string; observation_id: string } }>(packageKey, "llm_input"),
  ]);
  if (input.package_sha256 !== artifact.package_sha256 || input.package.package_id !== artifact.package_id
    || input.package.analysis_id !== analysis.analysis_id || input.package.observation_id !== observation.observation_id
    || analysis.observation_id !== observation.observation_id || evidence.analysis_id !== analysis.analysis_id
    || evidence.observation_id !== observation.observation_id) {
    throw new Error("The saved answer and its original evidence could not be verified together.");
  }
  return { analysis, artifact, observation, evidence };
}
