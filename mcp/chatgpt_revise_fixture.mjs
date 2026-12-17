import assert from 'node:assert/strict';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { InMemoryTransport } from '@modelcontextprotocol/sdk/inMemory.js';
import { JobStore } from './job_store.js';
import { buildWorkflowServer } from './workflow_tools.js';
import { drawLines } from './corpus_lines.mjs';

const POOL = drawLines({
  n: 16,
  tag: 'chatgpt-revise/lines',
  words: '2-8',
  plain: true,
  readable: true,
  keyed: true,
}).lines;

function storeFor(t) {
  const directory = mkdtempSync(join(tmpdir(), 'chatgpt-mcp-'));
  t.after(() => rmSync(directory, { recursive: true, force: true }));
  return { directory, store: new JobStore(directory) };
}

async function connect(t, domain, sessions) {
  const server = await buildWorkflowServer({ domain, sessions });
  const [a, b] = InMemoryTransport.createLinkedPair();
  const client = new Client({ name: 'chatgpt-contract-test', version: '1' }, { capabilities: {} });
  await server.connect(a);
  await client.connect(b);
  t.after(async () => {
    await client.close();
    await server.close();
  });
  return client;
}
async function connectShared(t, sessions) {
  const server = await buildWorkflowServer({ sessions, compatibility: true });
  const [a, b] = InMemoryTransport.createLinkedPair();
  const client = new Client({ name: 'shared-contract-test', version: '1' }, { capabilities: {} });
  await server.connect(a);
  await client.connect(b);
  t.after(async () => {
    await client.close();
    await server.close();
  });
  return client;
}
const data = (result) => {
  assert(result.structuredContent, JSON.stringify(result));
  return result.structuredContent;
};
const call = (client, name, args) => client.callTool({ name, arguments: args });

export { POOL, storeFor, connect, connectShared, data, call };
