import { Context } from '@deepseek-ai/cordis';
import SystemPrompt from '@deepseek-ai/dsh-system-prompt';
import ToolsService from '@deepseek-ai/dsh-tools';
import * as nativeExecutor from '@deepseek-ai/dsh-tool-executor-native';
import * as mcpClient from '@deepseek-ai/dsh-mcp-client';
import type { McpConfig } from '@cader/config';
import { mcpEnvironment } from '@cader/config';
import { invokeTool } from './tool-call.js';
import { assertToolArguments, ToolArgumentsError } from './tool-validation.js';
import { randomUUID } from 'node:crypto';
import { nativeCreateRejection } from './native-create.js';
import { ObservedMcpCallError } from './execution-evidence.js';
import { captureEvidence } from './capture-evidence.js';
import type { CaptureReceipt } from './capture-evidence.js';

/** Preserve protocol failure evidence. Owners redact this before displaying/persisting. */
export class McpCallError extends Error {
  readonly code: string = 'MCP_TOOL_FAILED';
  constructor(readonly tool: string, readonly failure: unknown) {
    super(`MCP_TOOL_FAILED: ${tool}`); this.name = 'McpCallError';
  }
}
export class CadObservationTimeoutError extends McpCallError {
  override readonly code = 'CAD_OBSERVATION_TIMEOUT';
  constructor(tool:string,failure:unknown){super(tool,failure);this.name='CadObservationTimeoutError';this.message='CAD_OBSERVATION_TIMEOUT';}
}
export class NativeCreateNotInvokedError extends McpCallError {
  constructor(readonly requestId:string, readonly evidence:Record<string,unknown>) {
    super('new_drawing',{error:{message:'Native new-document preflight failed; MCP received the request, but Documents.Add was not invoked.'},native_create:evidence});
    this.name='NativeCreateNotInvokedError';
  }
}
export class NativeCaptureSafeError extends McpCallError {
  constructor(readonly evidence:CaptureReceipt){
    super('export_current_view',{native_capture:evidence});this.name='NativeCaptureSafeError';
  }
}

export const MANAGED_TOOLS = ['get_backend_status', 'create_working_document', 'execute_atomic_batch',
  'get_job_status', 'query_entities_page', 'save_document_as', 'reopen_document'] as const;

/** Program-only client. No Agent, model, generic shell or tools exposed to children. */
export async function createMcpClient(config: McpConfig) {
  const ctx = new Context();
  try {
    await ctx.plugin(SystemPrompt);
    await ctx.plugin(ToolsService);
    await ctx.plugin(nativeExecutor);
    await ctx.plugin(mcpClient, { serverName: config.server_name, transport: 'stdio', command: config.command,
      args: config.args, cwd: config.cwd, env: mcpEnvironment(config), startupTimeoutMs: config.startup_timeout_ms,
      toolCallTimeoutMs: Math.max(config.tool_timeout_ms,config.checkpoint_timeout_ms??0,config.observation_timeout_ms??0), failOnStartupError: true, reconnect: { enabled: false } });
    return {
      definitions: () => ctx.tools.schemas().map(tool => ctx.tools.get(tool.name)!),
      toolNames: () => ctx.tools.schemas().map(tool => tool.name.replace(`mcp__${config.server_name}__`, '')),
      async call(name: string, args: Record<string, unknown>, callId?: string): Promise<unknown> {
        const definition = ctx.tools.get(`mcp__${config.server_name}__${name}`);
        if (!definition) throw new ToolArgumentsError(name,[{path:'/',keyword:'tool',message:'Tool is absent from this local registry; no request sent'}]);
        const properties=(definition.parameters as {properties?:Record<string,unknown>}).properties;
        const requestId=['new_drawing','export_current_view'].includes(name)&&properties?.request_id ? callId??randomUUID():undefined;
        const payload=requestId?{...args,request_id:requestId}:args;
        assertToolArguments(definition, payload);
        const lifecycle=name==='execute_observed_operation'&&['fork_checkpoint','get_checkpoint_snapshot'].includes(String(args.operation));
        const observation=name==='query_entities'||name==='execute_observed_operation'&&['query_entities','query_verification_entities'].includes(String(args.operation));
        const timeout=lifecycle?(config.checkpoint_timeout_ms??config.tool_timeout_ms):observation?(config.observation_timeout_ms??config.tool_timeout_ms):config.tool_timeout_ms;
        const result = await invokeTool(ctx, `mcp__${config.server_name}__${name}`, payload, AbortSignal.timeout(timeout), callId);
        if(result.isError&&observation&&/^TimeoutError:/.test(result.error.message))throw new CadObservationTimeoutError(name,{error:result.error,content:result.content.filter(block=>block.type==='text')});
        if(result.isError&&requestId&&name==='new_drawing'){
          const evidence=nativeCreateRejection(result.error.message,requestId);
          if(evidence)throw new NativeCreateNotInvokedError(requestId,evidence);
        }
        if(result.isError&&requestId&&name==='export_current_view'){
          try{
            const evidence=captureEvidence(JSON.parse(result.error.message),requestId,String(args.file_path));
            if(evidence)throw new NativeCaptureSafeError(evidence);
          }catch(error){if(error instanceof NativeCaptureSafeError)throw error;}
        }
        if(result.isError&&name==='execute_observed_operation'){
          let envelope:unknown;try{envelope=JSON.parse(result.error.message);}catch{/* Unstructured failure cannot prove a native outcome. */}
          if(envelope&&typeof envelope==='object')throw new ObservedMcpCallError(envelope);
        }
        if (result.isError) throw new McpCallError(name, { error: result.error,
          content: result.content.filter(block => block.type === 'text') });
        const value = result.value as { structuredContent?: unknown; content?: { type: string; text?: string }[] };
        if (value.structuredContent && typeof value.structuredContent === 'object') {
          const wrapped = value.structuredContent as Record<string, unknown>;
          if (Object.keys(wrapped).length === 1 && typeof wrapped.result === 'string') {
            try { return JSON.parse(wrapped.result); } catch { return wrapped.result; }
          }
          return value.structuredContent;
        }
        const text = value.content?.filter(block => block.type === 'text').map(block => block.text ?? '').join('');
        if (!text) throw new Error('INVALID_MCP_RESULT');
        try { return JSON.parse(text); } catch { return text; }
      },
      dispose: () => ctx.fiber.dispose(),
    };
  } catch (error) { await ctx.fiber.dispose(); throw error; }
}

export async function createManagedClient(config: McpConfig) {
  const client = await createMcpClient(config);
  return { ...client, async call(name: string, args: Record<string, unknown>) {
    if (!(MANAGED_TOOLS as readonly string[]).includes(name)) throw new Error('UNSUPPORTED_MANAGED_TOOL');
    return client.call(name, args);
  } };
}
