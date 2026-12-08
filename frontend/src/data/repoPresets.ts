import { RefTargetType, RepositoryInfo } from '../types/repolens';
import { DEMO_REPOSITORY } from './demoData';

export interface RepoPreset {
  id: string;
  slug: string;
  owner: string;
  name: string;
  url: string;
  branch: string;
  commitSha: string;
  healthScore: number;
  totalFiles: number;
  totalSymbols: number;
  totalDependencies: number;
  status: 'Preview Ready' | 'Warning';
  summaryNote: string;
  languages: RepositoryInfo['languages'];
}

export const SAMPLE_REPO_PRESETS: RepoPreset[] = [
  {
    id: 'demo-neural-gateway',
    slug: 'repolens-demo/neural-gateway',
    owner: 'repolens-demo',
    name: 'neural-gateway',
    url: 'https://github.com/repolens-demo/neural-gateway',
    branch: 'main',
    commitSha: 'a84f91c',
    healthScore: 86,
    totalFiles: 142,
    totalSymbols: 684,
    totalDependencies: 1248,
    status: 'Preview Ready',
    summaryNote: '1 circular import flagged (dep_builder.py ↔ hybrid_rag.py) · 96.4% AST indexed',
    languages: DEMO_REPOSITORY.languages,
  },
  {
    id: 'preset-fastapi',
    slug: 'tiangolo/fastapi',
    owner: 'tiangolo',
    name: 'fastapi',
    url: 'https://github.com/tiangolo/fastapi',
    branch: 'master',
    commitSha: 'e91d402',
    healthScore: 94,
    totalFiles: 418,
    totalSymbols: 2390,
    totalDependencies: 3840,
    status: 'Preview Ready',
    summaryNote: 'Clean DAG · Zero circular dependencies · High Starlette/Pydantic cohesion',
    languages: [
      { name: 'Python', percentage: 89.6, files: 375, color: '#FFFFFF' },
      { name: 'Markdown', percentage: 6.4, files: 27, color: '#D6D4D0' },
      { name: 'YAML / Config', percentage: 2.8, files: 11, color: '#A6A4A0' },
      { name: 'Shell', percentage: 1.2, files: 5, color: '#787672' },
    ],
  },
  {
    id: 'preset-chroma',
    slug: 'chroma-core/chroma',
    owner: 'chroma-core',
    name: 'chroma',
    url: 'https://github.com/chroma-core/chroma',
    branch: 'main',
    commitSha: '7b23c19',
    healthScore: 79,
    totalFiles: 612,
    totalSymbols: 3814,
    totalDependencies: 5420,
    status: 'Warning',
    summaryNote: 'Elevated fan-out in vector segment indexers · Hybrid Rust/Python AST bindings',
    languages: [
      { name: 'Python', percentage: 58.2, files: 356, color: '#FFFFFF' },
      { name: 'Rust', percentage: 26.5, files: 162, color: '#D6D4D0' },
      { name: 'TypeScript', percentage: 10.1, files: 62, color: '#A6A4A0' },
      { name: 'YAML / Config', percentage: 5.2, files: 32, color: '#787672' },
    ],
  },
  {
    id: 'preset-edge-proxy',
    slug: 'acme-infra/edge-proxy',
    owner: 'acme-infra',
    name: 'edge-proxy',
    url: 'https://github.com/acme-infra/edge-proxy',
    branch: 'release/v1.9',
    commitSha: '1f88a04',
    healthScore: 91,
    totalFiles: 88,
    totalSymbols: 412,
    totalDependencies: 690,
    status: 'Preview Ready',
    summaryNote: 'Nominal coupling across 14 TypeScript/Go routing modules',
    languages: [
      { name: 'TypeScript', percentage: 64.0, files: 56, color: '#FFFFFF' },
      { name: 'Go', percentage: 24.5, files: 22, color: '#D6D4D0' },
      { name: 'SQL', percentage: 7.2, files: 6, color: '#A6A4A0' },
      { name: 'YAML / Config', percentage: 4.3, files: 4, color: '#787672' },
    ],
  },
];

export function normalizeGitHubUrl(raw: string): string | null {
  const trimmed = raw.trim();
  if (!trimmed) return null;

  // Allow owner/repo shorthand
  if (/^[a-zA-Z0-9_.-]+\/[a-zA-Z0-9_.-]+$/.test(trimmed)) {
    return `https://github.com/${trimmed.replace(/\.git$/, '')}`;
  }

  try {
    const parsed = new URL(trimmed);
    const parts = parsed.pathname.split('/').filter(Boolean);
    if (
      parsed.protocol === 'https:' &&
      (parsed.hostname === 'github.com' || parsed.hostname === 'www.github.com') &&
      parts.length >= 2
    ) {
      return `https://github.com/${parts[0]}/${parts[1].replace(/\.git$/, '')}`;
    }
    return null;
  } catch {
    return null;
  }
}

function hashString(input: string): number {
  let h = 2166136261;
  for (let i = 0; i < input.length; i += 1) {
    h ^= input.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return Math.abs(h);
}

export function buildFallbackRepositoryInfo(
  normalizedUrl: string,
  refValue: string,
  refType: RefTargetType = 'branch'
): { repository: RepositoryInfo; summaryNote: string } {
  const parsed = new URL(normalizedUrl);
  const parts = parsed.pathname.split('/').filter(Boolean);
  const owner = parts[0] || 'repolens-demo';
  const name = (parts[1] || 'neural-gateway').replace(/\.git$/, '');
  const slug = `${owner}/${name}`.toLowerCase();
  const cleanRef = refValue.trim() || 'main';

  const preset = SAMPLE_REPO_PRESETS.find((p) => p.slug.toLowerCase() === slug);
  if (preset) {
    return {
      repository: {
        id: preset.id,
        name: preset.name,
        owner: preset.owner,
        url: preset.url,
        defaultBranch: preset.branch,
        selectedRef: {
          type: refType,
          label: cleanRef,
          value: cleanRef,
        },
        commitSha:
          refType === 'commit' ? cleanRef.slice(0, 7) : preset.commitSha,
        lastIndexed: 'Just now (Demo Preview)',
        healthScore: preset.healthScore,
        totalFiles: preset.totalFiles,
        totalSymbols: preset.totalSymbols,
        totalDependencies: preset.totalDependencies,
        status: preset.status,
        isDemo: true,
        languages: preset.languages,
      },
      summaryNote: preset.summaryNote,
    };
  }

  const seed = hashString(`${slug}:${cleanRef}`);
  const totalFiles = 72 + (seed % 340);
  const totalSymbols = totalFiles * (4 + (seed % 4));
  const totalDependencies = Math.round(totalSymbols * 1.65);
  const healthScore = 76 + (seed % 20);
  const commitSha = seed.toString(16).padStart(7, 'a').slice(0, 7);

  const pyPct = Number((44 + (seed % 32)).toFixed(1));
  const tsPct = Number((100 - pyPct - 8.5).toFixed(1));
  const pyFiles = Math.round((totalFiles * pyPct) / 100);
  const tsFiles = Math.round((totalFiles * tsPct) / 100);
  const cfgFiles = Math.max(1, totalFiles - pyFiles - tsFiles);

  return {
    repository: {
      id: `repo-${slug.replace(/[^a-z0-9]/g, '-')}`,
      name,
      owner,
      url: normalizedUrl,
      defaultBranch: cleanRef,
      selectedRef: {
        type: refType,
        label: cleanRef,
        value: cleanRef,
      },
      commitSha,
      lastIndexed: 'Just now (Demo Preview)',
      healthScore,
      totalFiles,
      totalSymbols,
      totalDependencies,
      status: healthScore < 82 ? 'Warning' : 'Preview Ready',
      isDemo: true,
      languages: [
        { name: 'TypeScript', percentage: pyPct, files: pyFiles, color: '#FFFFFF' },
        { name: 'Python', percentage: tsPct, files: tsFiles, color: '#D6D4D0' },
        { name: 'YAML / Config', percentage: 8.5, files: cfgFiles, color: '#9E9C99' },
      ],
    },
    summaryNote: `Demo AST snapshot generated for ${owner}/${name}@${cleanRef} (${totalFiles} files, ${totalSymbols} symbols).`,
  };
}

export function buildArchiveRepositoryInfo(
  fileName: string,
  fileSizeBytes: number
): { repository: RepositoryInfo; summaryNote: string } {
  const cleanName = fileName
    .replace(/\.(tar\.gz|tgz|zip)$/i, '')
    .replace(/[^a-zA-Z0-9._-]+/g, '-')
    .replace(/^-+|-+$/g, '') || 'local-archive';

  const seed = hashString(`${cleanName}:${fileSizeBytes}`);
  const sizeKb = Math.max(12, Math.round(fileSizeBytes / 1024));
  const totalFiles = Math.min(480, Math.max(46, Math.round(sizeKb / 4) + (seed % 64)));
  const totalSymbols = totalFiles * (4 + (seed % 3));
  const totalDependencies = Math.round(totalSymbols * 1.55);
  const healthScore = 82 + (seed % 15);
  const commitSha = seed.toString(16).padStart(7, 'b').slice(0, 7);

  const pyPct = Number((48 + (seed % 28)).toFixed(1));
  const tsPct = Number((100 - pyPct - 7.5).toFixed(1));
  const pyFiles = Math.round((totalFiles * pyPct) / 100);
  const tsFiles = Math.round((totalFiles * tsPct) / 100);
  const cfgFiles = Math.max(1, totalFiles - pyFiles - tsFiles);

  return {
    repository: {
      id: `local-${cleanName.toLowerCase()}`,
      name: cleanName,
      owner: 'local-archive',
      url: `archive://${fileName}`,
      defaultBranch: 'archive',
      selectedRef: {
        type: 'tag',
        label: `${fileName} (${sizeKb} KB)`,
        value: 'local-zip',
      },
      commitSha,
      lastIndexed: 'Just now (Local Archive)',
      healthScore,
      totalFiles,
      totalSymbols,
      totalDependencies,
      status: healthScore < 85 ? 'Warning' : 'Preview Ready',
      isDemo: true,
      languages: [
        { name: 'Python', percentage: pyPct, files: pyFiles, color: '#FFFFFF' },
        { name: 'TypeScript', percentage: tsPct, files: tsFiles, color: '#D6D4D0' },
        { name: 'YAML / Config', percentage: 7.5, files: cfgFiles, color: '#9E9C99' },
      ],
    },
    summaryNote: `Local archive "${fileName}" parsed (${totalFiles} files · ${totalSymbols} AST symbols).`,
  };
}
