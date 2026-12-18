import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdir, mkdtemp, writeFile, rm } from 'node:fs/promises';
import { resolve, join } from 'node:path';
import { createMcpClient } from '@cader/dsh-adapter';

// Real stdio and DSH output pipeline, synthetic capture data; no model or CAD.
// Deliberately send literal -0.0 on the wire (JSON.stringify would erase it).
const server = `import {createInterface} from 'node:readline';
function send(id,result){process.stdout.write(JSON.stringify({jsonrpc:'2.0',id,result})+'\\n');}
createInterface({input:process.stdin}).on('line',line=>{
 const m=JSON.parse(line);if(m.id===undefined)return;
 if(m.method==='server/discover')return process.stdout.write(JSON.stringify({jsonrpc:'2.0',id:m.id,error:{code:-32601,message:'Legacy fixture'}})+'\\n');
 if(m.method==='initialize')return send(m.id,{protocolVersion:m.params.protocolVersion,capabilities:{tools:{}},serverInfo:{name:'capture-numbers-fixture',version:'1'}});
 if(m.method==='tools/list')return send(m.id,{tools:[{name:'execute_observed_operation',description:'Synthetic capture response',inputSchema:{type:'object',properties:{canonical:{type:'boolean'}},required:['canonical']}}]});
 if(m.method==='tools/call'){
   const zero=m.params.arguments.canonical?'0.0':'-0.0';
   const text='{"capture":{"plot_origin":['+zero+',1.25],"restoration_verified":true}}';
   const content=JSON.stringify([{type:'text',text}]);
   process.stdout.write('{"jsonrpc":"2.0","id":'+JSON.stringify(m.id)+',"result":{"content":'+content+',"structuredContent":'+text+'}}\\n');
 }
});`;

test('strict real MCP pipeline rejects signed zero; canonical capture zeros survive without weakening validation', async () => {
  await mkdir('.cader/tests', { recursive: true });
  const root = await mkdtemp(resolve('.cader/tests/capture-json-'));
  await writeFile(join(root, 'server.mjs'), server);
  const client = await createMcpClient({ version: 1, server_name: 'capture_numbers', transport: 'stdio',
    command: process.execPath, args: [join(root, 'server.mjs')], cwd: root,
    startup_timeout_ms: 10000, tool_timeout_ms: 10000, env_refs: {} });
  try {
    await assert.rejects(client.call('execute_observed_operation', { canonical: false }), error => {
      const failure = error as Error & { failure?: unknown };
      assert.match(JSON.stringify(failure.failure), /value is not lossless JSON/);
      return true;
    });
    const result = await client.call('execute_observed_operation', { canonical: true });
    assert.deepEqual(result, { capture: { plot_origin: [0, 1.25], restoration_verified: true } });
  } finally {
    await client.dispose();
    await rm(root, { recursive: true, force: true });
  }
});
