import type {GenerateOptions}from'@deepseek-ai/dsh-llm';

/** Admission estimate, never provider settlement. Text uses a conservative UTF8
 * byte count; images reserve by displayed pixels when adapter pricing is not
 * available. No prompt, image bytes or hidden reasoning enter the diagnostic. */
export function estimateModelRequest(request:GenerateOptions,defaultMaxTokens:number){
 const output=request.maxTokens??defaultMaxTokens;
 if(!Number.isSafeInteger(output)||output<1)throw Error('MODEL_REQUEST_ESTIMATE_INVALID');
 let imageTokens=0,images=0;
 const json=JSON.stringify({system:request.system,messages:request.messages,tools:request.tools,toolHistory:request.toolHistory},(_key,value)=>{
  if(value&&typeof value==='object'&&value.type==='image'&&value.attachment){
   const a=value.attachment;
   if(!value.offloaded){if(!Number.isSafeInteger(a.width)||!Number.isSafeInteger(a.height)||a.width<1||a.height<1||a.width*a.height>40_000_000)throw Error('MODEL_REQUEST_ESTIMATE_INVALID');images++;imageTokens+=Math.ceil(a.width*a.height/16)+4096;}
   return{type:'image',offloaded:Boolean(value.offloaded),width:a.width,height:a.height};
  }
  return value;
 });
 const textBytes=Buffer.byteLength(json,'utf8'),input=textBytes+4096+request.messages.length*64+(request.tools?.length??0)*64+imageTokens;
 const reserved=input+output;if(!Number.isSafeInteger(reserved))throw Error('MODEL_REQUEST_ESTIMATE_INVALID');
 return{input_estimate:input,output_reserve:output,reserved_tokens:reserved,text_bytes:textBytes,images,image_reserve:imageTokens,method:'utf8-text-plus-conservative-pixel-reserve/1',settlement:'Actual provider usage remains authoritative; image/tokenizer estimates are not a guaranteed billing bound'};
}
