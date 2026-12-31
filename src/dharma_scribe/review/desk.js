"use strict";
const $ = id => document.getElementById(id);
const audio = $("audio"), size = 60;
let data, view = [], item, page = 0, dirty = false, busy = false;
const message = (s, bad=false) => {
  $("notice").textContent=s;
  $("notice").classList.toggle("warn",bad);
};
async function api(path,body) {
  const response=await fetch(path,body?{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)}:{});
  const result=await response.json();
  if(!response.ok) throw Error(result.error || response.statusText);
  return result;
}
async function act(fn) {
  if(busy) return;
  busy=true;
  $("edit").inert=true;
  message("");
  try {await fn()} catch(e){message(e.message,true)}
  finally {busy=false;$("edit").inert=false}
}
function node(tag,value) {
  const e=document.createElement(tag);
  e.textContent=value;
  return e;
}
function refresh(recenter=true) {
  const rows=data.rows, n=rows.filter(r=>r.done).length;
  $("meter").max=rows.length;$("meter").value=n;
  $("count").textContent=n+" / "+rows.length+" 已提交 · "+rows.filter(r=>r.flag).length+" 存疑 · "+rows.filter(r=>r.draft).length+" 草稿";
  const state=$("filter").value,tier=$("tier").value,q=$("query").value.trim().toLowerCase();
  view=rows.filter(r=>(r.id+" "+r.audio).toLowerCase().includes(q) &&
    (state==="all" || (state==="todo"?!r.done:r[state])) &&
    (!tier || r.priority===tier || r[tier] || (tier==="focus" && r.queued && r.priority!=="P2" && !r.done)));
  const index=item?view.findIndex(r=>r.id===item.id):-1;
  const pages=Math.max(1,Math.ceil(view.length/size));
  page=recenter && index>=0?Math.floor(index/size):Math.min(page,pages-1);
  $("back").disabled=!page;$("more").disabled=page+1>=pages;
  $("matches").textContent="筛选结果　"+view.length+" 段";
  $("page").textContent=(page+1)+" / "+pages;
  $("list").replaceChildren();
  for(const row of view.slice(page*size,(page+1)*size)){
    const b=node("button",row.id);
    const badge=node("span",(row.priority||"")+" "+(row.flag?"存疑":row.draft?"草稿":row.done?"完成":""));
    if(row.flag) badge.className="warn";
    b.append(badge);
    if(row.id===item?.id)b.className="selected";
    b.onclick=()=>act(()=>navigate(row.id));
    $("list").append(b);
  }
  $("prev").disabled=index<=0;$("next").disabled=index===view.length-1;
  if(recenter) $("list").querySelector(".selected")?.scrollIntoView({block:"nearest"});
}
function cards() {
  $("cards").replaceChildren();
  for(const entry of item.drafts||[]){
    const box=node("article","");
    box.append(node("strong",entry.name));
    if(entry.text===null) box.append("缺稿");
    else if(entry.text==="")box.append("空输出");
    else if($("raw").checked)box.append(entry.text);
    else for(const [s,op] of entry.diff)box.append(op==="equal"?document.createTextNode(s):node("mark",op==="delete"?"〔缺 "+s+"〕":s));
    $("cards").append(box);
  }
}
function clock(t) {
  return new Date(t*1000).toISOString().slice(11,23);
}
async function show(id) {
  const next=await api("/item?id="+encodeURIComponent(id));
  audio.pause();
  if(item?.id!==next.id){
    audio.src="/audio?id="+encodeURIComponent(next.id);
    audio.playbackRate=Number($("speed").value);
  }
  item=next;dirty=false;
  $("uid").textContent=id;
  $("times").textContent=clock(item.start)+" – "+clock(item.end);
  $("locked").hidden=!item.locked;$("compare").hidden=item.locked;
  $("tags").textContent=item.locked?"":[item.priority,...item.labels,
    item.window.length>1?"共同窗口 "+item.window.join("、"):"",
    "高亮显示与首稿不同的文字"].filter(Boolean).join(" · ");
  cards();
  const a=item.advice;
  $("evidence").hidden=!a;
  $("advice").replaceChildren();
  if(a){
    const add=value=>$("advice").append(node("p",value));
    add("原稿　"+(a.original||"无独立底稿"));
    add("建议　"+(a.proposed||"待听辨")+"　"+a.changes.join("、"));
    if(a.reasons.length)add("机器提示　"+a.reasons.join("、"));
    if(a.pending.includes("修订依据已变化"))add("旧修订依据已变化，请对照修订记录。");
    for(const [word,target] of Object.entries(a.variants))add("候选异写　"+word+" → "+target+"（请听辨）");
    for(const h of a.hits)add(h.kind+" · "+h.location+"　"+h.excerpt);
    if(!a.hits.length)add("暂无可定位的出处。");
    for(const q of a.questions)add("第 "+q.block+" 段 · "+q.kind+"　"+q.text);
    for(const b of a.reading){
      add("底稿快照 · 第 "+b.number+" 段　"+b.text);
      for(const h of b.hits)if(h.kind!=="确认词表")add(h.kind+" · "+h.location+"　"+h.match);
    }
  }
  $("refs").replaceChildren();
  for(const r of item.refs||[])$("refs").append(node("p",r.id+" · "+(r.section||"")+" · "+(r.page||"—")+" 页　"+r.text));
  for(const r of item.context||[])$("refs").append(node("p",r.side+"段 "+r.id+"　"+r.text));
  if(!$("refs").childNodes.length)$("refs").append("暂无关联资料");
  const note=item.note, v=note.draft||note.final||{};
  for(const k of ["text","memo","who"])$(k).value=v[k]||"";
  $("kind").value=v.kind||"普通话讲解";
  if(!$("kind").value)$("kind").selectedIndex=0;
  $("flag").checked=v.flag==="存疑";
  $("state").textContent=(note.final?note.final.flag:"未提交")+(note.draft?" · 草稿":"")+" · 版本 "+note.rev;
  $("discard").disabled=!note.draft;
  const action=note.final?(note.final.flag==="存疑"?"复评":"更新"):"提交";
  $("save").textContent=action;$("advance").textContent=action+"并下一段";
  $("history").replaceChildren();
  for(const e of item.history)$("history").append(node("p","v"+e.rev+" · "+({draft:"草稿",submit:"提交",recheck:"复评",discard:"放弃草稿"}[e.action])+" · "+new Date(e.at).toLocaleString()));
  refresh();
}
async function save(action){
  const values=Object.fromEntries(["text","memo","kind","who"].map(k=>[k,$(k).value]));
  values.flag=$("flag").checked?"存疑":"通过";
  const note=await api("/save",{id:item.id,rev:item.note.rev,action,values});
  item.note=note;dirty=false;
  const row=data.rows.find(r=>r.id===item.id);
  if(note.final && note.final.flag!=="存疑" && !item.advice?.pending.includes("修订依据已变化"))row.editorial=false;
  Object.assign(row,{done:!!note.final,draft:!!note.draft,flag:note.final?.flag==="存疑"});
}
async function navigate(id) {
  if(!id)return;
  if(dirty)await save("draft");
  await show(id);
}
function neighbor(delta) {
  return view[view.findIndex(r=>r.id===item.id)+delta]?.id;
}
async function submit(advance){
  const next=neighbor(1);
  await save(item.note.final?"recheck":"submit");
  await show(advance&&next?next:item.id);
  message(advance&&!next?"已提交，已到筛选列表末尾":"已保存");
}
$("prev").onclick=()=>act(()=>navigate(neighbor(-1)));
$("next").onclick=()=>act(()=>navigate(neighbor(1)));
$("draft").onclick=()=>act(async()=>{await save("draft");await show(item.id);message("已保存草稿")});
$("discard").onclick=()=>act(async()=>{if(confirm("放弃本段草稿，保留原提交记录？")){await save("discard");await show(item.id)}});
$("save").onclick=()=>act(()=>submit(false));
$("advance").onclick=()=>act(()=>submit(true));
$("export").onclick=()=>act(async()=>{
  if(dirty){await save("draft");await show(item.id)}
  const r=await api("/export",{});
  message("已导出 "+r.completed+" 段，含 "+r.flagged+" 段存疑。备份含 "+r.drafts+" 份草稿。保存位置 "+r.output);
});
for(const k of ["text","memo","who","flag","kind"])$(k).oninput=()=>{dirty=true;$("state").textContent="尚未保存";message("")};
for(const k of ["filter","tier","query"])$(k).oninput=()=>{page=0;refresh(false)};
$("raw").onchange=cards;
$("back").onclick=()=>{page--;refresh(false);$("list").scrollTop=0};
$("more").onclick=()=>{page++;refresh(false);$("list").scrollTop=0};
$("loop").onchange=()=>audio.loop=$("loop").checked;
$("speed").onchange=()=>audio.playbackRate=Number($("speed").value);
$("minus").onclick=()=>audio.currentTime=Math.max(0,audio.currentTime-3);
$("plus").onclick=()=>audio.currentTime=Math.min(audio.duration||0,audio.currentTime+3);
audio.onerror=()=>message("音频不可用，请检查原音路径及切片哈希",true);
window.onbeforeunload=e=>{if(dirty){e.preventDefault();e.returnValue=""}};
document.onkeydown=e=>{
  if(e.isComposing||!item||busy)return;
  const k=e.key.toLowerCase();
  const id=e.ctrlKey?({s:"draft",enter:"advance"})[k]:e.altKey?({j:"minus",l:"plus",arrowleft:"prev",arrowright:"next",k:"play"," ":"play"})[k]:null;
  if(!id)return;
  e.preventDefault();
  if(e.repeat)return;
  if(id==="play")audio.paused?audio.play().catch(e=>message(e.message,true)):audio.pause();
  else $(id).click();
};
act(async()=>{
  data=await api("/list");
  $("mode").textContent=data.mode==="blind"?"独立盲听":"对照校勘";
  $("tier").hidden=data.mode==="blind";
  $("title").textContent=data.title;
  refresh();
  await show((view.find(r=>r.draft)||view.find(r=>!r.done)||view[0]).id);
});
