import type {
  AnalysisReport,
  MetricSample,
  NormalizedMetricSeries,
  ObservationSnapshot,
  OperationalEvidencePackage,
  WorkloadConfiguration,
} from "./types";

export type ChartPoint = { timestamp: string; value: number };
export type ChartLine = { id: string; label: string; color: string; points: ChartPoint[]; reference?: boolean; referenceStyle?: "requested" | "observed" };
export type ChartModel = { id: string; title: string; unit: string; lines: ChartLine[]; unavailable: string | null };

const POD_COLORS = ["#70d7e8", "#78e2c1", "#f2bf78", "#c4a7e7", "#ff9a9a"];

function cpuMillicores(value: string | null | undefined): number | null {
  if (!value) return null;
  const match = /^(\d+(?:\.\d+)?)(m?)$/.exec(value);
  if (!match) return null;
  const parsed = Number(match[1]);
  return Number.isFinite(parsed) ? parsed * (match[2] === "m" ? 1 : 1000) : null;
}

function memoryMiB(value: string | null | undefined): number | null {
  if (!value) return null;
  const match = /^(\d+(?:\.\d+)?)(Ki|Mi|Gi)$/.exec(value);
  if (!match) return null;
  const parsed = Number(match[1]);
  const factor = match[2] === "Ki" ? 1 / 1024 : match[2] === "Gi" ? 1024 : 1;
  return Number.isFinite(parsed) ? parsed * factor : null;
}

function intervalDeltas(series: NormalizedMetricSeries): Array<{ key: string; timestamp: string; delta: number; seconds: number }> {
  const values: Array<{ key: string; timestamp: string; delta: number; seconds: number }> = [];
  for (let index = 1; index < series.samples.length; index += 1) {
    const previous = series.samples[index - 1]; const current = series.samples[index];
    const seconds = (Date.parse(current.timestamp) - Date.parse(previous.timestamp)) / 1000;
    const delta = current.value - previous.value;
    if (Number.isFinite(seconds) && seconds > 0 && Number.isFinite(delta) && delta >= 0) values.push({ key: `${previous.timestamp}|${current.timestamp}`, timestamp: current.timestamp, delta, seconds });
  }
  return values;
}

function podName(series: NormalizedMetricSeries): string {
  return series.labels.pod ?? "workload";
}

function measurementLines(series: NormalizedMetricSeries[], map: (sample: MetricSample) => number): ChartLine[] {
  return series.map((item, index) => ({
    id: `${item.signal_name}:${podName(item)}:${index}`,
    label: podName(item),
    color: POD_COLORS[index % POD_COLORS.length],
    points: item.samples.map((sample) => ({ timestamp: sample.timestamp, value: map(sample) })).filter((sample) => Number.isFinite(sample.value)),
  }));
}

function rateLines(series: NormalizedMetricSeries[], scale: number): ChartLine[] {
  return series.map((item, index) => ({
    id: `${item.signal_name}:${podName(item)}:${index}`,
    label: podName(item),
    color: POD_COLORS[index % POD_COLORS.length],
    points: intervalDeltas(item).map((value) => ({ timestamp: value.timestamp, value: value.delta / value.seconds * scale })),
  })).filter((line) => line.points.length > 0);
}

function aggregateCounterRates(series: NormalizedMetricSeries[], scale: number): ChartLine[] {
  const byPod = new Map<string, Map<string, { timestamp: string; value: number }>>();
  for (const item of series) {
    const pod = podName(item); const values = byPod.get(pod) ?? new Map<string, { timestamp: string; value: number }>();
    for (const delta of intervalDeltas(item)) {
      const current = values.get(delta.key);
      values.set(delta.key, { timestamp: delta.timestamp, value: (current?.value ?? 0) + delta.delta / delta.seconds * scale });
    }
    byPod.set(pod, values);
  }
  return [...byPod.entries()].map(([pod, values], index) => ({ id: `rate:${pod}`, label: pod, color: POD_COLORS[index % POD_COLORS.length], points: [...values.values()].sort((left, right) => left.timestamp.localeCompare(right.timestamp)) }));
}

function throttleLines(series: NormalizedMetricSeries[]): ChartLine[] {
  const periods = new Map(series.filter((item) => item.signal_name === "cpu_cfs_periods_total").map((item) => [podName(item), item]));
  return series.filter((item) => item.signal_name === "cpu_cfs_throttled_periods_total").flatMap((item, index) => {
    const denominator = periods.get(podName(item));
    if (!denominator) return [];
    const periodDeltas = new Map(intervalDeltas(denominator).map((value) => [value.key, value]));
    const points = intervalDeltas(item).flatMap((value) => {
      const period = periodDeltas.get(value.key);
      return period && period.delta > 0 ? [{ timestamp: value.timestamp, value: value.delta / period.delta * 100 }] : [];
    });
    return points.length ? [{ id: `throttle:${podName(item)}`, label: podName(item), color: POD_COLORS[index % POD_COLORS.length], points }] : [];
  });
}

function latencyLines(series: NormalizedMetricSeries[]): ChartLine[] {
  const sums = series.filter((item) => item.signal_name === "http_request_duration_seconds_sum");
  const counts = series.filter((item) => item.signal_name === "http_request_duration_seconds_count");
  const aggregate = (items: NormalizedMetricSeries[]) => {
    const result = new Map<string, Map<string, { timestamp: string; delta: number }>>();
    for (const item of items) {
      const pod = podName(item); const values = result.get(pod) ?? new Map<string, { timestamp: string; delta: number }>();
      for (const delta of intervalDeltas(item)) {
        const current = values.get(delta.key);
        values.set(delta.key, { timestamp: delta.timestamp, delta: (current?.delta ?? 0) + delta.delta });
      }
      result.set(pod, values);
    }
    return result;
  };
  const sumValues = aggregate(sums); const countValues = aggregate(counts);
  return [...sumValues.entries()].flatMap(([pod, values], index) => {
    const denominators = countValues.get(pod);
    if (!denominators) return [];
    const points = [...values.entries()].flatMap(([key, value]) => {
      const count = denominators.get(key);
      return count && count.delta > 0 ? [{ timestamp: value.timestamp, value: value.delta / count.delta * 1000 }] : [];
    }).sort((left, right) => left.timestamp.localeCompare(right.timestamp));
    return points.length ? [{ id: `latency:${pod}`, label: pod, color: POD_COLORS[index % POD_COLORS.length], points }] : [];
  });
}

function references(requested: WorkloadConfiguration | null, observed: ObservationSnapshot, resource: "cpu" | "memory"): ChartLine[] {
  const actual = observed.workload_snapshot.container_resources.find((item) => item.container_name === "application");
  const parser = resource === "cpu" ? cpuMillicores : memoryMiB;
  const requestedValues = resource === "cpu" ? [requested?.cpu_request, requested?.cpu_limit] : [requested?.memory_request, requested?.memory_limit];
  const observedValues = resource === "cpu" ? [actual?.cpu_request, actual?.cpu_limit] : [actual?.memory_request, actual?.memory_limit];
  const names = ["request", "limit"];
  return [
    ...requestedValues.flatMap((value, index) => { const parsed = parser(value); return parsed === null ? [] : [{ id: `requested-${resource}-${names[index]}`, label: `Requested ${names[index]} (${value})`, color: "#70d7e8", points: [{ timestamp: observed.raw_metrics_snapshot.interval_start, value: parsed }, { timestamp: observed.raw_metrics_snapshot.interval_end, value: parsed }], reference: true, referenceStyle: "requested" as const }]; }),
    ...observedValues.flatMap((value, index) => { const parsed = parser(value); return parsed === null ? [] : [{ id: `observed-${resource}-${names[index]}`, label: `Observed ${names[index]} (${value})`, color: "#f2bf78", points: [{ timestamp: observed.raw_metrics_snapshot.interval_start, value: parsed }, { timestamp: observed.raw_metrics_snapshot.interval_end, value: parsed }], reference: true, referenceStyle: "observed" as const }]; }),
  ];
}

function missingReason(observation: ObservationSnapshot, fields: string[]): string {
  const missing = observation.raw_metrics_snapshot.missing_data.find((item) => fields.includes(item.field));
  return missing ? `${missing.field}: ${missing.reason}` : "No usable samples were recorded for this interval.";
}

export function buildChartModels(observation: ObservationSnapshot, requested: WorkloadConfiguration | null): ChartModel[] {
  const series = observation.normalized_series;
  const cpu = rateLines(series.filter((item) => item.signal_name === "cpu_usage_seconds_total"), 1000);
  const throttle = throttleLines(series);
  const memory = measurementLines(series.filter((item) => item.signal_name === "memory_working_set_bytes"), (sample) => sample.value / 1024 ** 2);
  const workSeries = series.filter((item) => item.labels.route === "/work");
  const requests = aggregateCounterRates(workSeries.filter((item) => item.signal_name === "http_requests_total"), 1);
  const latency = latencyLines(workSeries);
  const model = (id: string, title: string, unit: string, measurements: ChartLine[], refs: ChartLine[], missingFields: string[]): ChartModel => ({ id, title, unit, lines: [...measurements, ...refs], unavailable: measurements.length ? null : missingReason(observation, missingFields) });
  return [
    model("cpu", "CPU usage", "millicores", cpu, references(requested, observation, "cpu"), ["container_cpu_usage_seconds_total"]),
    model("throttle", "CPU throttling", "% periods", throttle, [], ["container_cpu_cfs_periods_total", "container_cpu_cfs_throttled_periods_total"]),
    model("memory", "Memory working set", "MiB", memory, references(requested, observation, "memory"), ["container_memory_working_set_bytes"]),
    model("requests", "HTTP request rate", "requests/sec", requests, [], ["kri_http_requests_total"]),
    model("latency", "HTTP mean latency", "milliseconds", latency, [], ["kri_http_request_duration_seconds_sum", "kri_http_request_duration_seconds_count"]),
  ];
}

function formatTick(value: number): string {
  if (value >= 1000) return value.toFixed(0);
  if (value >= 100) return value.toFixed(1);
  if (value >= 10) return value.toFixed(2);
  return value.toFixed(3).replace(/0+$/, "").replace(/\.$/, "");
}

function TimeSeriesChart({ chart }: { chart: ChartModel }) {
  const measurements = chart.lines.filter((line) => !line.reference);
  if (chart.unavailable || !measurements.some((line) => line.points.length)) return <article className="metric-chart unavailable"><h3>{chart.title}</h3><p>Unavailable: {chart.unavailable}</p></article>;
  const points = chart.lines.flatMap((line) => line.points); const times = points.map((point) => Date.parse(point.timestamp)).filter(Number.isFinite); const values = points.map((point) => point.value).filter(Number.isFinite);
  const minTime = Math.min(...times); const maxTime = Math.max(...times); const maxValue = Math.max(...values, 0); const yMax = maxValue > 0 ? maxValue * 1.08 : 1;
  const left = 44; const right = 10; const top = 10; const bottom = 25; const width = 520; const height = 170; const plotWidth = width - left - right; const plotHeight = height - top - bottom;
  const x = (timestamp: string) => left + (Date.parse(timestamp) - minTime) / Math.max(maxTime - minTime, 1) * plotWidth;
  const y = (value: number) => top + (1 - value / yMax) * plotHeight;
  const timeLabel = (timestamp: number) => new Date(timestamp).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false });
  return <article className="metric-chart"><div className="chart-title"><h3>{chart.title}</h3><span>{chart.unit}</span></div><svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label={`${chart.title} time series`} preserveAspectRatio="none"><line className="chart-axis" x1={left} y1={top} x2={left} y2={height - bottom} /><line className="chart-axis" x1={left} y1={height - bottom} x2={width - right} y2={height - bottom} /><line className="chart-grid" x1={left} y1={top} x2={width - right} y2={top} /><text className="axis-label" x={left - 5} y={top + 4} textAnchor="end">{formatTick(yMax)}</text><text className="axis-label" x={left - 5} y={height - bottom + 4} textAnchor="end">0</text><text className="axis-label" x={left} y={height - 5}>{timeLabel(minTime)}</text><text className="axis-label" x={width - right} y={height - 5} textAnchor="end">{timeLabel(maxTime)}</text>{chart.lines.map((line) => <g key={line.id}><polyline className={`chart-line ${line.reference ? `reference ${line.referenceStyle}` : "measurement"}`} stroke={line.color} points={line.points.map((point) => `${x(point.timestamp)},${y(point.value)}`).join(" ")} />{!line.reference && line.points.map((point) => <circle key={`${line.id}:${point.timestamp}`} className="chart-point" cx={x(point.timestamp)} cy={y(point.value)} r="3" fill={line.color}><title>{line.label} · {new Date(point.timestamp).toISOString()} · {formatTick(point.value)} {chart.unit}</title></circle>)}</g>)}</svg><div className="chart-legend">{chart.lines.map((line) => <span className={line.reference ? `reference ${line.referenceStyle}` : ""} key={line.id}><i style={{ backgroundColor: line.color }} />{line.label}</span>)}</div></article>;
}

export function MetricsCharts({ observation, requested }: { observation: ObservationSnapshot | null; requested: WorkloadConfiguration | null }) {
  if (!observation) return <p className="empty">Run an experiment to collect fresh Prometheus measurements.</p>;
  return <><p className="observation-window">UTC interval {observation.raw_metrics_snapshot.interval_start} – {observation.raw_metrics_snapshot.interval_end}</p><div className="charts-grid">{buildChartModels(observation, requested).map((chart) => <TimeSeriesChart chart={chart} key={chart.id} />)}</div></>;
}

function quantitySummary(configuration: WorkloadConfiguration | null): string {
  return configuration ? `CPU ${configuration.cpu_request} / ${configuration.cpu_limit}; memory ${configuration.memory_request} / ${configuration.memory_limit}; ${configuration.replicas} replicas` : "Unavailable";
}

function observedConfiguration(observation: ObservationSnapshot): string {
  const resources = observation.workload_snapshot.container_resources.find((item) => item.container_name === "application");
  return resources ? `CPU ${resources.cpu_request ?? "missing"} / ${resources.cpu_limit ?? "missing"}; memory ${resources.memory_request ?? "missing"} / ${resources.memory_limit ?? "missing"}; ${observation.workload_snapshot.pods.length} Pods` : "Application container resources unavailable";
}

export function EvidenceContent({ evidence, observation, analysis, requested }: { evidence: OperationalEvidencePackage; observation: ObservationSnapshot | null; analysis: AnalysisReport | null; requested: WorkloadConfiguration | null }) {
  const groupedHits = new Map<string, { hit: OperationalEvidencePackage["bundles"][number]["retrieval"]["hits"][number]; associations: Array<{ source: string; score: number }> }>();
  for (const bundle of evidence.bundles) for (const hit of bundle.retrieval.hits) {
    const current = groupedHits.get(hit.chunk.chunk_id) ?? { hit, associations: [] };
    current.associations.push({ source: bundle.source_id ? `${bundle.query_kind} ${bundle.source_id}` : bundle.query_kind, score: hit.score });
    groupedHits.set(hit.chunk.chunk_id, current);
  }
  const referencedStatistics = new Set([...(analysis?.conditions ?? []), ...(analysis?.recommendations ?? [])].flatMap((item) => item.statistic_ids ?? []));
  const usefulStatisticNames = new Set(["cpu_average_cores", "cpu_peak_cores", "cpu_throttle_period_ratio", "memory_working_set_max_bytes", "memory_working_set_p95_bytes", "http_request_rate_per_second", "http_latency_mean_seconds", "http_latency_p95_seconds"]);
  const displayedStatistics = analysis?.statistics.filter((item) => referencedStatistics.has(item.statistic_id) || usefulStatisticNames.has(item.name)) ?? [];
  return <div className="evidence-sections">
    <section className="observed-evidence"><h3>Observed Evidence</h3>{observation && analysis ? <><div className="fact-grid"><div><strong>Observation interval</strong><span>{observation.raw_metrics_snapshot.interval_start}<br />{observation.raw_metrics_snapshot.interval_end}</span></div><div><strong>Pods</strong><span>{observation.workload_snapshot.pods.map((pod) => pod.name).join(", ")}</span></div><div><strong>Requested configuration</strong><span>{quantitySummary(requested)}</span></div><div><strong>Observed in Kubernetes</strong><span>{observedConfiguration(observation)}</span></div></div><div className="statistic-list">{displayedStatistics.map((statistic) => <div className="statistic-row" key={statistic.statistic_id}><span><strong>{statistic.name.replaceAll("_", " ")}</strong>{statistic.labels?.pod && <small>{statistic.labels.pod}</small>}</span><code>{String(statistic.value)} {statistic.unit}</code></div>)}</div>{analysis.recommendations.map((recommendation) => <div className="recommendation-evidence" key={recommendation.recommendation_id}><strong>{recommendation.resource.replaceAll("_", " ")}: {recommendation.current_value} → {recommendation.recommended_value}</strong><span>Calculated from {recommendation.statistic_ids?.map((id) => analysis.statistics.find((item) => item.statistic_id === id)?.name.replaceAll("_", " ") ?? id).join(", ") ?? "the referenced deterministic evidence"}.</span></div>)}</> : <p className="empty">No fresh observation and deterministic analysis are available.</p>}</section>
    <section className="retrieved-knowledge"><h3>Retrieved Knowledge</h3><p className="evidence-note">Scores show retrieval relevance, not confidence or proof of an incident.</p>{groupedHits.size ? <div className="knowledge-list">{[...groupedHits.values()].map(({ hit, associations }) => { const excerpt = hit.chunk.text.replace(/^#+\s+[^\n]+\n+/, "").replaceAll("\n", " ").slice(0, 220); return <article className="knowledge-card" key={hit.chunk.chunk_id}><div className="knowledge-heading"><div><strong>{hit.chunk.document_title}</strong><span>{hit.chunk.section}</span></div><code>{hit.chunk.chunk_id}</code></div><div className="retrieval-associations">{associations.map((association, index) => <span key={`${association.source}:${index}`}>{association.source} · score {String(association.score)}</span>)}</div><p>{excerpt}{hit.chunk.text.length > 220 ? "…" : ""}</p><details><summary>Full retrieved chunk and citations</summary><p className="full-chunk">{hit.chunk.text}</p><div className="source-links">{hit.chunk.sources.map((source) => source.uri.startsWith("http") ? <a key={source.source_id} href={source.uri} target="_blank" rel="noreferrer">{source.title} · {source.source_id}</a> : <span key={source.source_id}>{source.title} · {source.source_id}</span>)}</div><p className="citation-identity">Point {hit.chunk.point_id} · document {hit.chunk.document_id}</p></details></article>; })}</div> : <p className="empty">No verified Qdrant evidence is available.</p>}</section>
  </div>;
}
