"""Standalone, network-free view for the fixed practice sheets."""

# The inline HTML, CSS and JavaScript are shipped as a single local page.
# ruff: noqa: E501
PAGE = r"""<!doctype html>
<html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; img-src data:; style-src 'unsafe-inline'; connect-src 'none'">
<title>Cader · 原生文字样本</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f3f5f4;color:#172e32;font:14px/1.5 "Segoe UI","Microsoft YaHei",sans-serif}
main{max-width:1480px;margin:auto;padding:24px 32px}header,.bar,.tabs,.nav,.pair,.hero{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
header,.pair,.nav{justify-content:space-between}header{border-bottom:1px solid #d6dfdc;padding-bottom:14px}
h1,h2,h3,p{margin:0}h1{font-size:23px;letter-spacing:.02em}h2{font-size:22px;line-height:1.4}
.brand{color:#087465;font-weight:700;font-size:13px;letter-spacing:.1em;margin-bottom:4px}
small,.desc{font-size:12px;color:#617270}.desc{line-height:1.75}.hero{gap:24px}.hero strong{font-size:22px;display:block}
button,select,input{font:inherit;color:inherit;background:white;border:1px solid #ccd7d4;border-radius:7px;padding:7px 11px}
button,select{cursor:pointer}button:hover{border-color:#007665}button:disabled{opacity:.4;cursor:auto}
.tabs button.active{background:#086956;color:white;border-color:transparent}.tabs #bad.active{background:#ab481b}
.bar{margin:14px 0 16px}.tabs{gap:6px}#q{width:183px}
.layout{display:grid;grid-template-columns:minmax(0,1.55fr) minmax(325px,1fr);gap:20px;align-items:start}
.gallery{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin:10px 0}
.card{text-align:left;min-width:0;display:block;padding:10px 12px;background:#fff;box-shadow:0 1px 2px #142c2505;border-color:#dce4e1}
.card.selected{border-color:#007665;box-shadow:0 0 0 1.5px #007665}
.pic{height:64px;display:flex;align-items:center;justify-content:center;background:white;margin-bottom:5px;overflow:hidden}
.pic img{object-fit:contain;max-width:100%;height:52px;image-rendering:pixelated}
.card strong{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:15px}.card small{font-size:12px}
aside{position:sticky;top:14px;background:#fff;padding:20px;border-radius:12px;border:1px solid #d8e0de}
.tag{padding:4px 9px;border-radius:6px;background:#e4f3ee;color:#11614e;font-size:12px;font-weight:600}
.tag.warn,.warn{color:#a84114;background:#fff2e6}.warn{border-radius:7px;padding:9px 12px}
.frame{position:relative;display:flex;align-items:center;justify-content:center;text-align:center;min-height:92px;height:130px;background:#fff;border:1px solid #dce4e1;border-radius:6px;overflow:hidden;margin:6px 0 9px}
#detail{height:86px}#detail img{height:68px;max-width:96%;object-fit:contain;image-rendering:pixelated}
canvas{max-height:100%;max-width:100%;object-fit:contain;image-rendering:pixelated}
dl{display:grid;grid-template-columns:68px 1fr 68px 1fr;gap:8px 4px;font-size:13px}
dt{color:#667774}dd{margin:0;font-variant-numeric:tabular-nums;overflow-wrap:anywhere}
hr{border:0;border-top:1px solid #e1e7e5;margin:16px 0}.nav{font-size:13px}
.nav button{padding:5px 12px}#outline{accent-color:#086956}#status{color:#506562}
.legend{display:inline-block;width:9px;height:9px;border:2px solid #007967;margin-right:4px}
.legend.alt{border-color:#da6a20}footer{margin-top:18px;color:#5c706e;font-size:12px}
@media(max-width:1150px){.gallery{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:810px){main{padding:14px}.layout{display:flex;flex-direction:column-reverse}.layout>*{width:100%}aside{position:static;padding:14px}.hero{gap:14px}.hero strong{font-size:19px}h1{font-size:21px}}
</style>
<main>
<header><div><div class="brand">CADER &nbsp; / &nbsp; AUTOCAD 2026</div><h1>原生文字样本核验</h1></div>
<div class="hero" id="metrics"></div></header>
<div class="bar"><div class="tabs"><button id="good">合格样本</button><button id="bad">隔离项</button><button id="demo">演示图</button></div>
<input id="q" placeholder="搜索文字或样本 ID" aria-label="搜索文字或样本 ID">
<select id="font" aria-label="字体"></select><select id="type" aria-label="类别"></select><select id="angle" aria-label="方向"></select>
<select id="size" aria-label="字高"><option value="">全部字高</option><option value="s">小于 20</option><option value="l">20 及以上</option></select>
<button id="reset">重置</button></div>
<div class="layout"><section><div class="nav"><span id="status"></span><div><button id="prev">上一页</button> <button id="next">下一页</button></div></div>
<div id="grid" class="gallery"></div></section>
<aside><div class="pair"><h2 id="title"></h2><span id="tag" class="tag"></span></div><div class="desc" id="subtitle"></div>
<hr><div class="pair"><strong>原生打印窗口</strong><label><input type="checkbox" id="outline" checked> 叠加框</label></div>
<div class="frame"><canvas id="window"></canvas></div>
<small><span class="legend"></span>实际墨迹 &nbsp; <span class="legend alt"></span>复开 TEXTBOX</small><hr>
<div id="section"><strong>转正裁片</strong><div id="detail" class="frame"></div></div><div id="notice"></div>
<dl id="attrs"></dl><div id="checks" class="desc"></div></aside></div>
<footer>数据来自 4 张合成工作图。所有图片均在本页内嵌。墨迹框和打印窗口按左上角坐标、宽、高记录，单位为像素。方向为原图的 CAD 逆时针角。左右方向键可逐项抽查。演示图不参与训练或验证。</footer>
</main>
<script id="records" type="application/json">__DATA__</script>
<script>
'use strict';
const D=JSON.parse(document.getElementById('records').textContent),rows=D.items,$=id=>document.getElementById(id);
const names={CADER:'黑体',CADER_SONG:'宋体',CADER_HZ:'大字体 SHX',CADER_TXT:'TXT SHX',CADER_SIMPLEX:'Simplex SHX',CADER_ISO:'ISOCP'};
const types={han_char:'单汉字',id_char:'字母数字',chinese:'中文行',identifier:'电气编号',mixed:'混合行'};
const part={train:'训练',validation:'验证',public_demo:'演示'};
const element=(tag,text,css)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(css)n.className=css;return n};
const put=(p,tag,text,css)=>{const n=element(tag,text,css);p.append(n);return n};
const groups={good:rows.filter(r=>!r.reason&&r.batch!=='pilot'),bad:rows.filter(r=>r.reason),demo:rows.filter(r=>r.batch==='pilot'&&!r.reason)};
for(const [label,v] of [['工作图复开',Object.keys(D.audits).length+' / 4'],['训练',groups.good.filter(r=>r.split==='train').length],['验证',groups.good.filter(r=>r.split==='validation').length],['字体样式',Object.keys(names).length],['隔离',groups.bad.length]]){const p=put($('metrics'),'div');put(p,'strong',v);put(p,'small',label)}
function select(id,title,values){$(id).add(new Option(title,''));for(const [k,v] of Object.entries(values))$(id).add(new Option(v,k))}
select('font','全部字体',names);select('type','全部类别',types);select('angle','全部方向',{0:'水平 0°',90:'旋转 90°',270:'旋转 270°'});
let mode='good',filtered=[],cursor=0,current=null,source=null,lastBatch='',per=12;
function paint(){
 const cn=$('window'),c=cn.getContext('2d');c.clearRect(0,0,cn.width,cn.height);
 if(!current||!source||!source.naturalWidth||source.dataset.batch!==current.batch)return;
 const [x,y,w,h]=current.window,scale=Math.max(1,Math.min(3,1100/w,360/h));
 cn.width=Math.round(w*scale);cn.height=Math.round(h*scale);c.imageSmoothingEnabled=false;
 c.drawImage(source,x,y,w,h,0,0,cn.width,cn.height);
 if(!$('outline').checked)return;
 function rect(v,color,dashed){if(!v)return;const [a,b,u,t]=v;c.strokeStyle=color;c.lineWidth=Math.max(1.2,scale*.7);c.setLineDash(dashed?[5,3]:[]);c.strokeRect((a-x)*scale,(b-y)*scale,u*scale,t*scale)}
 rect(current.box,'#007967',false);const b=current.textbox;if(b)rect([b[0],b[1],b[2]-b[0],b[3]-b[1]],'#da6a20',true)
}
function selectRow(r){
 current=r;$('attrs').replaceChildren();$('notice').replaceChildren();$('detail').replaceChildren();
 $('title').textContent=r?r.text:'没有符合条件的样本';$('subtitle').textContent=r?r.id+'  ·  '+names[r.style]+'  ·  '+types[r.category]:'请调整筛选项';
 $('tag').textContent=r?(r.reason?'隔离':part[r.split]):'';$('tag').className='tag'+(r&&r.reason?' warn':'');
 $('section').hidden=!r||!!r.reason;$('checks').textContent='';
 if(!r){paint();return}
 if(lastBatch!==r.batch){source=new Image();source.dataset.batch=r.batch;source.onload=paint;source.src=D.pages[r.batch];lastBatch=r.batch}
 paint();
 if(r.reason){put($('notice'),'div','该项未纳入训练。'+(r.reason==='inconsistent_textbox'?'打印墨迹与复开文字边界的偏差超过阈值。':'墨迹不足或接近窗口边缘。'),'warn')}
 else{const im=new Image();im.src=r.pic;im.alt=r.text;$('detail').append(im)}
 const props=[['字高',r.height],['字宽因子',r.factor],['原图方向',r.rotation+'°'],['边界偏差',r.max_edge_error===undefined?'—':r.max_edge_error.toFixed(2)+' px'],['墨迹宽高',r.box?r.box.slice(2).join(' × '):'—'],['句柄',r.handle]];
 for(const [k,v] of props){put($('attrs'),'dt',k);put($('attrs'),'dd',v)}
 const s=D.audits[r.batch],f=s.styles[r.style];
 $('checks').textContent='工作图 '+r.batch+' 共 '+s.text+' 条 TEXT，已复开核对内容、样式、字高、字宽、角度与位置。字体依据为 STYLE'+(f.findfile?'、文件摘要':'')+(f.bigfont?'、大字体摘要':'')+(f.pdf?'、PDF 字体族':'')+'。'
}
function draw(){
 const page=Math.floor(cursor/per),start=page*per,g=$('grid');g.replaceChildren();
 $('status').textContent=filtered.length?'共 '+filtered.length+' 项  ·  第 '+(page+1)+' / '+Math.ceil(filtered.length/per)+' 页':'0 项';
 $('prev').disabled=page===0;$('next').disabled=start+per>=filtered.length;
 filtered.slice(start,start+per).forEach((r,i)=>{const card=put(g,'button',undefined,'card'+(i+start===cursor?' selected':''));const p=put(card,'div',undefined,'pic'),im=new Image();im.alt=r.text;im.src=r.pic;p.append(im);
 const title=put(card,'div',undefined,'pair');put(title,'strong',r.text);put(title,'small',r.rotation+'°');put(card,'small',names[r.style]+'  ·  '+r.height+'  ·  '+r.id);card.onclick=()=>{cursor=start+i;draw()}});
 selectRow(filtered[cursor])
}
function filter(){const term=$('q').value.trim().toUpperCase();filtered=groups[mode].filter(r=>(!term||(r.id+' '+r.text).toUpperCase().includes(term))&&(!$('font').value||$('font').value===r.style)&&(!$('type').value||$('type').value===r.category)&&(!$('angle').value||+$('angle').value===r.rotation)&&(!$('size').value||($('size').value==='s')===(r.height<20)));cursor=0;draw()}
function change(m){mode=m;for(const k of Object.keys(groups))$(k).classList.toggle('active',k===mode);for(const k of ['q','font','type','angle','size'])$(k).value='';filter()}
for(const k of Object.keys(groups)){$(k).textContent+='  '+groups[k].length;$(k).onclick=()=>change(k)}
for(const k of ['q','font','type','angle','size'])$(k).oninput=filter;
$('reset').onclick=()=>change('good');$('outline').onchange=paint;$('prev').onclick=()=>{cursor=(Math.floor(cursor/per)-1)*per;draw()};$('next').onclick=()=>{cursor=(Math.floor(cursor/per)+1)*per;draw()};
document.onkeydown=e=>{if(['INPUT','SELECT'].includes(e.target.tagName))return;if(['ArrowLeft','ArrowRight'].includes(e.key)&&filtered.length){cursor=Math.max(0,Math.min(filtered.length-1,cursor+(e.key==='ArrowLeft'?-1:1)));draw()}};
change('good')
</script></html>"""
