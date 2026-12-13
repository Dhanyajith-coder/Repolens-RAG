import assert from 'node:assert/strict';
import { afterEach, test } from 'node:test';
import {
  BackendRequestError,
  buildApiUrl,
  normalizeChatResponse,
  RepoLensApiService,
  validateRepoUrlSecurity,
} from './api';

const originalFetch = globalThis.fetch;
Object.defineProperty(globalThis, 'window', { configurable: true, value: globalThis });

afterEach(() => {
  globalThis.fetch = originalFetch;
});

test('buildApiUrl joins API paths without adding the legacy prefix', () => {
  assert.equal(buildApiUrl('http://localhost:8000/', '/health'), 'http://localhost:8000/health');
  assert.equal(
    buildApiUrl('http://localhost:8000/api/v1', '/api/repos'),
    'http://localhost:8000/api/repos'
  );
});

test('GitHub URL validation matches the backend repository URL shape', () => {
  assert.equal(
    validateRepoUrlSecurity('https://github.com/pallets/itsdangerous.git/').normalizedUrl,
    'https://github.com/pallets/itsdangerous'
  );
  for (const invalidUrl of [
    'https://github.com/pallets/itsdangerous/tree/main',
    'https://github.com//pallets/itsdangerous',
    'https://user@github.com/pallets/itsdangerous',
    'https://github.com:443/pallets/itsdangerous',
    'https://github.com/pallets/itsdangerous?tab=readme',
    'https://github.com/pallets/itsdangerous?',
    'https://github.com/pallets/itsdangerous#',
    'https://github.com/pallets/itsdangerous%2fother',
  ]) {
    assert.equal(validateRepoUrlSecurity(invalidUrl).ok, false, invalidUrl);
  }
});

test('service requests use the shared backend paths and chat response contract', async () => {
  const requests: { url: string; init?: RequestInit }[] = [];
  globalThis.fetch = async (input, init) => {
    const url = String(input);
    requests.push({ url, init });
    const payload =
      url.endsWith('/health')
        ? { status: 'healthy', environment: 'test', ollama: { reachable: true, model: 'test-model', model_ready: true } }
        : url.endsWith('/api/repos')
          ? { repositories: [{ repo_id: 'org/repo', commit_sha: 'abc', chunk_count: 1, symbol_count: 1, relationship_count: 0, file_count: 1, files: ['src/main.py'] }] }
          : url.endsWith('/files')
            ? { files: [{ file_path: 'src/main.py', chunk_count: 1, symbols: [] }] }
            : url.includes('/file?')
              ? {
                  repo_id: 'org/repo',
                  file_path: 'src/main.py',
                  source_available: false,
                  total_lines: null,
                  content: 'print("ok")',
                  chunks: [],
                }
              : url.endsWith('/graph')
                ? { repo_id: 'org/repo', nodes: [], edges: [] }
                : {
                    answer: 'The answer [C1].',
                    citations: [{
                      citation_id: 'C1',
                      chunk_id: 'chunk-1',
                      file_path: 'src/main.py',
                      symbol_name: 'main',
                      start_line: 4,
                      end_line: 8,
                      excerpt: 'main()',
                    }],
                    validation: { valid: true, referenced: ['C1'], issues: [] },
                    conversation_id: 'conversation-1',
                  };
    return new Response(JSON.stringify(payload), { status: 200 });
  };

  const health = await RepoLensApiService.checkBackendHealth('http://api.test');
  assert.equal(health.connected, true);
  assert.equal(health.environment, 'test');
  assert.equal(health.ollama?.model, 'test-model');

  assert.equal((await RepoLensApiService.listRepositories('http://api.test'))[0].repo_id, 'org/repo');
  assert.equal((await RepoLensApiService.fetchRepositoryFiles('org/repo', 'http://api.test'))[0].file_path, 'src/main.py');
  assert.equal((await RepoLensApiService.fetchRepositoryFile('org/repo', 'src/main.py', 'http://api.test')).content, 'print("ok")');
  await RepoLensApiService.fetchRepositoryGraph('org/repo', 'http://api.test');

  const chat = await RepoLensApiService.queryCodeAssistant(
    { repo_id: 'org/repo', query: 'Where is main?', use_graph: true, graph_hop_depth: 3, top_k: 8 },
    'http://api.test'
  );
  assert.equal(chat.ok, true);
  assert.deepEqual(chat.data?.citations[0], {
    chunk_id: 'chunk-1',
    file_path: 'src/main.py',
    line_range: [4, 8],
    status: 'valid',
    symbol: 'main',
  });
  assert.equal(chat.data?.conversation_id, 'conversation-1');
  assert.deepEqual(chat.data?.validation, {
    valid: true,
    referenced: ['C1'],
    issues: [],
  });

  assert.deepEqual(
    requests.map(({ url }) => new URL(url).pathname),
    ['/health', '/api/repos', '/api/repos/org%2Frepo/files', '/api/repos/org%2Frepo/file', '/api/repos/org%2Frepo/graph', '/api/chat']
  );
  assert.equal(
    new URL(requests[3].url).searchParams.get('path'),
    'src/main.py'
  );
  const request = requests[requests.length - 1];
  assert.deepEqual(JSON.parse(String(request.init?.body)), {
    repo_id: 'org/repo',
    query: 'Where is main?',
    use_graph: true,
    graph_hop_depth: 3,
    top_k: 8,
  });
});

test('repository listing tolerates backend cold start without a 4.5 second abort', async () => {
  const timeoutDelays: number[] = [];
  const originalSetTimeout = window.setTimeout;
  window.setTimeout = ((handler: TimerHandler, timeout?: number) => {
    if (typeof timeout === 'number') timeoutDelays.push(timeout);
    return 0;
  }) as typeof window.setTimeout;
  globalThis.fetch = async () =>
    new Response(JSON.stringify({ repositories: [] }), { status: 200 });

  try {
    await RepoLensApiService.listRepositories('http://api.test');
    assert.deepEqual(timeoutDelays, [15000]);
  } finally {
    window.setTimeout = originalSetTimeout;
  }
});

test('chat requests allow at least 180 seconds for cold initialization', async () => {
  const timeoutDelays: number[] = [];
  const originalSetTimeout = window.setTimeout;
  window.setTimeout = ((handler: TimerHandler, timeout?: number) => {
    if (typeof timeout === 'number') timeoutDelays.push(timeout);
    return 0;
  }) as typeof window.setTimeout;
  globalThis.fetch = async () =>
    new Response(JSON.stringify({ answer: 'Ready.', citations: [] }), { status: 200 });

  try {
    const response = await RepoLensApiService.queryCodeAssistant(
      { repo_id: 'org/repo', query: 'Where is main?' },
      'http://api.test'
    );

    assert.equal(response.ok, true);
    assert.ok(timeoutDelays.includes(180000));
  } finally {
    window.setTimeout = originalSetTimeout;
  }
});

test('repository ingestion sends the URL and allows time for indexing', async () => {
  let requestUrl = '';
  let requestInit: RequestInit | undefined;
  const timeoutDelays: number[] = [];
  const originalSetTimeout = window.setTimeout;
  window.setTimeout = ((handler: TimerHandler, timeout?: number) => {
    if (typeof timeout === 'number') timeoutDelays.push(timeout);
    return 0;
  }) as typeof window.setTimeout;
  globalThis.fetch = async (input, init) => {
    requestUrl = String(input);
    requestInit = init;
    return new Response(
      JSON.stringify({
        job_id: 'job-1',
        repository: {
          repo_id: 'owner/repo',
          url: 'https://github.com/owner/repo',
          commit_sha: 'abc123',
          chunk_count: 2,
          symbol_count: 1,
          relationship_count: 0,
          file_count: 1,
          files: ['src/main.py'],
        },
        message: 'Indexed owner/repo.',
      }),
      { status: 201 }
    );
  };

  try {
    const result = await RepoLensApiService.ingestRepository(
      'https://github.com/owner/repo',
      'main',
      'http://api.test'
    );
    assert.equal(result.repository.repo_id, 'owner/repo');
    assert.equal(new URL(requestUrl).pathname, '/api/repos/ingest');
    assert.deepEqual(JSON.parse(String(requestInit?.body)), {
      repo_url: 'https://github.com/owner/repo',
      ref: 'main',
    });
    assert.ok(timeoutDelays.includes(600000));
  } finally {
    window.setTimeout = originalSetTimeout;
  }
});

test('repository ingestion surfaces backend validation details', async () => {
  globalThis.fetch = async () =>
    new Response(JSON.stringify({ detail: 'No Python source files were found.' }), {
      status: 422,
    });

  await assert.rejects(
    RepoLensApiService.ingestRepository('https://github.com/owner/repo', undefined, 'http://api.test'),
    (error: unknown) =>
      error instanceof BackendRequestError &&
      error.status === 422 &&
      error.message === 'No Python source files were found.'
  );
});

test('referenced citations are valid and unused retrieved citations are unreferenced', () => {
  const response = normalizeChatResponse({
    answer: 'The answer [C1].',
    citations: [
      { citation_id: 'C1', chunk_id: 'chunk-1', file_path: 'src/main.py', start_line: 1, end_line: 3 },
      { citation_id: 'C2', chunk_id: 'chunk-2', file_path: 'src/unused.py', start_line: 1, end_line: 2 },
    ],
    validation: { valid: true, referenced: ['C1'] },
  });

  assert.equal(response.citations[0].status, 'valid');
  assert.equal(response.citations[1].status, 'unreferenced');
});

test('referenced citations are invalid when backend validation fails', () => {
  const response = normalizeChatResponse({
    answer: 'The answer [C1].',
    citations: [
      { citation_id: 'C1', chunk_id: 'chunk-1', file_path: 'src/main.py', start_line: 1, end_line: 3 },
      { citation_id: 'C2', chunk_id: 'chunk-2', file_path: 'src/unused.py', start_line: 1, end_line: 2 },
    ],
    validation: { valid: false, referenced: ['C1'] },
  });

  assert.equal(response.citations[0].status, 'invalid');
  assert.equal(response.citations[1].status, 'unreferenced');
});

test('citation retry warnings are preserved without changing unreferenced status', () => {
  const validation = {
    valid: true,
    referenced: [],
    issues: [{
      severity: 'warning' as const,
      type: 'no_citations',
      detail: 'The answer did not reference any retrieved citation ids.',
    }],
  };
  const response = normalizeChatResponse({
    answer: 'The answer could not be tied to a source.',
    citations: [{ citation_id: 'C1', file_path: 'src/main.py', start_line: 1, end_line: 3 }],
    validation,
  });

  assert.equal(response.citations[0].status, 'unreferenced');
  assert.deepEqual(response.validation, validation);
});

test('citations remain unverified when backend validation is missing', () => {
  const response = normalizeChatResponse({
    answer: 'No validation result was returned.',
    citations: [{ citation_id: 'C1', file_path: 'src/main.py', start_line: 17, end_line: 28 }],
  });

  assert.equal(response.citations[0].status, 'unverified');
  assert.deepEqual(response.citations[0].line_range, [17, 28]);
});

test('chat citations keep missing, null, and zero line ranges unavailable', () => {
  const response = normalizeChatResponse({
    answer: 'Answer.',
    citations: [
      { citation_id: 'C1', file_path: 'src/missing.py' },
      { citation_id: 'C2', file_path: 'src/null.py', start_line: null, end_line: null },
      { citation_id: 'C3', file_path: 'src/zero.py', start_line: 0, end_line: 0 },
      { citation_id: 'C4', file_path: 'src/partial.py', start_line: 17, end_line: null },
    ],
  });

  assert.deepEqual(
    response.citations.map((citation) => citation.line_range),
    [null, null, null, null]
  );
  assert.equal(response.citations.some((citation) => citation.line_range?.includes(1)), false);
});

test('chat citations reject reversed and fractional line ranges', () => {
  const response = normalizeChatResponse({
    answer: 'Answer.',
    citations: [
      { citation_id: 'C1', file_path: 'src/reversed.py', start_line: 8, end_line: 4 },
      { citation_id: 'C2', file_path: 'src/fractional-start.py', start_line: 1.5, end_line: 4 },
      { citation_id: 'C3', file_path: 'src/fractional-end.py', start_line: 1, end_line: 4.5 },
    ],
  });

  assert.deepEqual(
    response.citations.map((citation) => citation.line_range),
    [null, null, null]
  );
});
