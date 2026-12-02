import test from'node:test';import assert from'node:assert/strict';import{mkdtemp,mkdir,writeFile,rm}from'node:fs/promises';import{resolve,join}from'node:path';import{createMcpClient}from'@cader/dsh-adapter';import{loadMcp}from'@cader/config';
const server=`import{appendFileSync}from'node:fs';import{createInterface}from'node:readline';function send(id,result){process.stdout.write(JSON.stringify({jsonrpc:'2.0',id,result})+String.fromCharCode(10));}createInterface({input:process.stdin}).on('line',line=>{appendFileSync(process.argv[1]+'.requests',line+String.fromCharCode(10));const m=JSON.parse(line);if(m.id===undefined)return;if(m.method==='server/discover')return process.stdout.write(JSON.stringify({jsonrpc:'2.0',id:m.id,error:{code:-32601,message:'Legacy MCP fixture'}})+String.fromCharCode(10));if(m.method==='initialize')return send(m.id,{protocolVersion:m.params.protocolVersion,capabilities:{tools:{}},serverInfo:{name:'offline-delay-fixture',version:'1'}});if(m.method==='tools/list')return send(m.id,{tools:[{name:'execute_observed_operation',description:'Read-only delay fixture',inputSchema:{type:'object',properties:{operation:{type:'string'}}}},{name:'get_backend_status',description:'Immediate fixture status',inputSchema:{type:'object'}}]});if(m.method==='tools/call'){const reply=()=>send(m.id,{content:[{type:'text',text:JSON.stringify({fixture:true,operation:m.params.arguments.operation})}]});if(m.params.name==='get_backend_status')reply();else setTimeout(reply,1600);}});`;
test('real stdio lifecycle deadline is distinct; normal operations keep their short budget and the connection survives',async()=>{
 await mkdir('.cader/tests',{recursive:true});const root=await mkdtemp(resolve('.cader/tests/checkpoint-deadline-'));await writeFile(join(root,'server.mjs'),server);const config:any={version:1,server_name:'delay',transport:'stdio',command:process.execPath,args:[join(root,'server.mjs')],cwd:root,startup_timeout_ms:10000,tool_timeout_ms:1000,checkpoint_timeout_ms:4000,env_refs:{}};
 const client=await createMcpClient(config);try{
  for(const operation of ['fork_checkpoint','get_checkpoint_snapshot'])assert.equal((await client.call('execute_observed_operation',{operation})as any).fixture,true);
  const start=Date.now();await assert.rejects(client.call('execute_observed_operation',{operation:'query_entities'}),(error:any)=>error.code==='CAD_OBSERVATION_TIMEOUT'&&error.failure.error.message.startsWith('TimeoutError:'));assert.ok(Date.now()-start<3000,'normal reads must not inherit long lifecycle deadline');assert.equal((await client.call('get_backend_status',{})as any).fixture,true);
 }finally{await client.dispose();await rm(root,{recursive:true,force:true});}
});
test('checkpoint deadline is optional and bounded in the real MCP config loader',async()=>{
 await mkdir('.cader/tests',{recursive:true});const root=await mkdtemp(resolve('.cader/tests/checkpoint-config-')),path=join(root,'config.json'),config={version:1,server_name:'fixture',transport:'stdio',command:process.execPath,args:[],cwd:root,startup_timeout_ms:1000,tool_timeout_ms:1000};
 try{await writeFile(path,JSON.stringify(config));assert.equal((await loadMcp(path)).checkpoint_timeout_ms,undefined);for(const value of [1000,600000,1800000]){await writeFile(path,JSON.stringify({...config,checkpoint_timeout_ms:value}));assert.equal((await loadMcp(path)).checkpoint_timeout_ms,value);}for(const value of [999,1800001]){await writeFile(path,JSON.stringify({...config,checkpoint_timeout_ms:value}));await assert.rejects(loadMcp(path));}}finally{await rm(root,{recursive:true,force:true});}
});

test('explicit full observation deadline permits slow reads but cannot extend CAD writes or checkpoint operations',async()=>{
 await mkdir('.cader/tests',{recursive:true});const root=await mkdtemp(resolve('.cader/tests/observation-deadline-'));await writeFile(join(root,'server.mjs'),server);
 const client=await createMcpClient({version:1,server_name:'delay',transport:'stdio',command:process.execPath,args:[join(root,'server.mjs')],cwd:root,startup_timeout_ms:10000,tool_timeout_ms:1000,observation_timeout_ms:4000,env_refs:{}});
 try{
  for(const operation of ['query_entities','query_verification_entities'])assert.equal((await client.call('execute_observed_operation',{operation}) as any).fixture,true);
  for(const operation of ['draw_text','save_document_artifact','export_current_view','fork_checkpoint','get_checkpoint_snapshot','query_entities_untrusted']){
   const start=Date.now();await assert.rejects(client.call('execute_observed_operation',{operation}));assert.ok(Date.now()-start<3000,operation+' must retain its original deadline');
  }
  assert.equal((await client.call('get_backend_status',{}) as any).fixture,true);
 }finally{await client.dispose();await rm(root,{recursive:true,force:true});}
});

test('full observation deadline is optional, explicit and bounded independently of the write timeout',async()=>{
 await mkdir('.cader/tests',{recursive:true});const root=await mkdtemp(resolve('.cader/tests/observation-config-')),path=join(root,'config.json'),config={version:1,server_name:'fixture',transport:'stdio',command:process.execPath,args:[],cwd:root,startup_timeout_ms:1000,tool_timeout_ms:1000};
 try{
  await writeFile(path,JSON.stringify(config));assert.equal((await loadMcp(path)).observation_timeout_ms,undefined);
  for(const value of [1000,600000,1800000]){await writeFile(path,JSON.stringify({...config,observation_timeout_ms:value}));const loaded=await loadMcp(path);assert.equal(loaded.observation_timeout_ms,value);assert.equal(loaded.tool_timeout_ms,1000);assert.equal(loaded.checkpoint_timeout_ms,undefined);}
  for(const value of [999,1800001,1500.5]){await writeFile(path,JSON.stringify({...config,observation_timeout_ms:value}));await assert.rejects(loadMcp(path));}
 }finally{await rm(root,{recursive:true,force:true});}
});
