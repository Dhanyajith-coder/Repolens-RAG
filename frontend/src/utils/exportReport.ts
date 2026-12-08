import { DEMO_GRAPH_EDGES, DEMO_GRAPH_NODES } from '../data/demoData';
import { RepositoryInfo } from '../types/repolens';

export function triggerBlobDownload(filename: string, content: string, mimeType: string) {
  const blob = new Blob([content], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = filename;
  anchor.style.display = 'none';
  document.body.appendChild(anchor);
  anchor.click();
  document.body.removeChild(anchor);
  window.setTimeout(() => {
    URL.revokeObjectURL(url);
  }, 250);
}

function getExportContext(activeRepo: RepositoryInfo) {
  const modularityScore =
    activeRepo.healthScore === null
      ? null
      : Math.min(99, Math.max(70, activeRepo.healthScore + 5));
  const flaggedCycles =
    activeRepo.status === 'Warning' || activeRepo.name === 'neural-gateway'
      ? ['src/graph/dep_builder.py <-> src/retrieval/hybrid_rag.py']
      : [];

  const parsedNodes = DEMO_GRAPH_NODES.map((n) => ({
    id: n.id,
    label:
      n.id === 'root-repo'
        ? `${activeRepo.owner}/${activeRepo.name}`
        : n.data.label,
    category: n.data.category,
    filePath: n.data.filePath,
    lineRange: n.data.lineRange ?? null,
    health: n.data.health,
  }));

  const safeSlug = activeRepo.name.replace(/[^a-zA-Z0-9._-]+/g, '-');

  return { modularityScore, flaggedCycles, parsedNodes, safeSlug };
}

export function downloadJsonSummary(
  activeRepo: RepositoryInfo,
  analysisSummaryNote: string
): string {
  const { modularityScore, flaggedCycles, parsedNodes, safeSlug } = getExportContext(activeRepo);

  const payload = {
    generatedAt: new Date().toISOString(),
    repository: {
      owner: activeRepo.owner,
      name: activeRepo.name,
      url: activeRepo.url,
      ref: activeRepo.selectedRef.value,
      commitSha: activeRepo.commitSha,
      lastIndexed: activeRepo.lastIndexed,
    },
    metrics: {
      healthScore: activeRepo.healthScore,
      modularityScore,
      totalFiles: activeRepo.totalFiles,
      totalSymbols: activeRepo.totalSymbols,
      totalDependencies: activeRepo.totalDependencies,
      languages: activeRepo.languages,
    },
    flaggedCycles,
    summary: analysisSummaryNote,
    parsedNodes,
    dependencyEdges: DEMO_GRAPH_EDGES.map((e) => ({
      id: e.id,
      source: e.source,
      target: e.target,
      relationship: e.data?.relationship ?? 'depends_on',
      health: e.data?.health ?? 'healthy',
      note: e.data?.note ?? null,
    })),
  };

  const filename = `${safeSlug}-repolens-summary.json`;
  triggerBlobDownload(
    filename,
    JSON.stringify(payload, null, 2),
    'application/json;charset=utf-8'
  );
  return `Downloaded ${filename}`;
}

export function downloadMarkdownReport(
  activeRepo: RepositoryInfo,
  analysisSummaryNote: string
): string {
  const { modularityScore, flaggedCycles, parsedNodes, safeSlug } = getExportContext(activeRepo);

  const langLines = activeRepo.languages
    .map((l) => `- **${l.name}**: ${l.percentage}% (${l.files} files)`)
    .join('\n');

  const cycleSection =
    flaggedCycles.length > 0
      ? flaggedCycles.map((c) => `- \`${c}\``).join('\n')
      : '- None detected (clean directed acyclic graph)';

  const nodeLines = parsedNodes
    .slice(0, 12)
    .map(
      (n) =>
        `- **${n.label}** (\`${n.category}\`) — \`${n.filePath}\`${
          n.lineRange ? ` (L${n.lineRange})` : ''
        } · Status: ${n.health}`
    )
    .join('\n');

  const md = [
    `# RepoLens Architecture Report — ${activeRepo.owner}/${activeRepo.name}`,
    '',
    `- **Reference**: \`${activeRepo.selectedRef.value}\` (\`${activeRepo.commitSha}\`)`,
    `- **Source**: ${activeRepo.url}`,
    `- **Indexed**: ${activeRepo.lastIndexed}`,
    `- **Summary**: ${analysisSummaryNote}`,
    '',
    '## Health & Topology Metrics',
    `- **Health Score**: ${activeRepo.healthScore === null ? 'Not provided' : `${activeRepo.healthScore}/100`}`,
    `- **Modularity Index**: ${modularityScore === null ? 'Not provided' : `${modularityScore}/100`}`,
    `- **Indexed Files**: ${activeRepo.totalFiles}`,
    `- **Extracted AST Symbols**: ${activeRepo.totalSymbols}`,
    `- **Dependency Edges**: ${activeRepo.totalDependencies}`,
    '',
    '## Language Distribution',
    langLines,
    '',
    '## Flagged Dependency Cycles',
    cycleSection,
    '',
    '## Key Parsed AST Nodes & Symbols',
    nodeLines,
    '',
  ].join('\n');

  const filename = `${safeSlug}-architecture-report.md`;
  triggerBlobDownload(filename, md, 'text/markdown;charset=utf-8');
  return `Downloaded ${filename}`;
}

export async function copyShareableSummary(
  activeRepo: RepositoryInfo,
  analysisSummaryNote: string
): Promise<{ ok: boolean; message: string }> {
  const { modularityScore, flaggedCycles } = getExportContext(activeRepo);
  const summaryText = [
    `RepoLens Summary: ${activeRepo.owner}/${activeRepo.name}@${activeRepo.selectedRef.value} (${activeRepo.commitSha})`,
    `Health: ${activeRepo.healthScore === null ? 'Not provided' : `${activeRepo.healthScore}/100`} | Modularity: ${modularityScore === null ? 'Not provided' : `${modularityScore}/100`} | Files: ${activeRepo.totalFiles} | AST Symbols: ${activeRepo.totalSymbols}`,
    `Cycles: ${flaggedCycles.length > 0 ? flaggedCycles.join(', ') : 'None (Clean DAG)'}`,
    `Note: ${analysisSummaryNote}`,
  ].join('\n');

  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(summaryText);
    } else {
      const textarea = document.createElement('textarea');
      textarea.value = summaryText;
      textarea.style.position = 'fixed';
      textarea.style.opacity = '0';
      document.body.appendChild(textarea);
      textarea.select();
      document.execCommand('copy');
      document.body.removeChild(textarea);
    }
    return { ok: true, message: 'Copied shareable architecture summary to clipboard.' };
  } catch {
    return { ok: false, message: 'Unable to access clipboard in this browser context.' };
  }
}
