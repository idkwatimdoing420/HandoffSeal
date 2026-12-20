'use strict';
const $ = id => document.getElementById(id);
const secret = location.hash.slice(1);
const dialog = document.querySelector('dialog');
const types = {
  require:['Requirement','permanent','Use a stable ID. Requirements cannot be overwritten.'],
  claim:['Agent claim','pass fail skip','Report a result for a registered requirement at this clean commit.'],
  review:['Evidence review','pass fail skip','Check the original evidence independently. The latest review settles this requirement for this revision.'],
  task:['Task','start progress done reopen','Resume existing work with progress. Use reopen only for a completed ID.'],
  checkpoint:['Checkpoint','resume','Describe exactly where the next person should resume.'],
  permission:['Permission','deny allow','Record an owner decision for an action ID. Allow expires on drift. This never grants access.']
};
let view, page='Requirements', bench, stale=true;
function el(tag,content,cls){
  const node=document.createElement(tag);
  node.textContent=content;
  if(cls) node.className=cls;
  return node;
}
async function api(op,extra={}){
  let res;
  try{res=await fetch('/api',{method:'POST',headers:{'Content-Type':'application/json','X-Session':secret},body:JSON.stringify({op,...extra}),signal:AbortSignal.timeout(20000)})}
  catch{
    const err=new Error('Cannot reach HandoffSeal. Click Refresh to retry. If the server stopped, reopen HandoffSeal, select the same project or sample and use the new tab. Check History before repeating a save.');
    err.disconnected=true;
    throw err;
  }
  const data=await res.json();
  if(!res.ok) throw Error(data.error);
  return data;
}
function error(e){
  stale=true;
  $('error').hidden=false;
  $('error').textContent=e.message;
  $('connection').textContent=e.disconnected?'Disconnected':'Refresh required';
  $('error').scrollIntoView({block:'center'});
  lockEdits();
  $('state').textContent='Refresh required';
}
async function refresh(){
  try{view=await api('read');stale=false;render()}catch(e){error(e)}
}
function lockEdits(){
  document.querySelectorAll('#add,#load,#panel .row button').forEach(button=>{
    button.disabled=stale;
    button.title=stale?'Refresh the project before editing':'';
  });
}
function openForm(kind='require',key=''){
  if(stale)return;
  $('kind').value=kind;
  options();
  $('key').value=key;
  $('agent').value='';
  $('note').value=$('warning').textContent='';
  dialog.showModal();
}
function options(){
  const [,values,hint]=types[$('kind').value];
  $('hint').textContent=hint;
  $('value').replaceChildren(...values.split(' ').map(v=>new Option(v,v)));
}
function row(title,detail,status,action){
  const line=el('div','','row'), left=el('div','');
  left.append(el('b',title),el('p',detail));
  line.append(left);
  if(status)line.append(el('span',status,'tag '+(['PASS','done','resolved'].includes(status)?'good':'')));
  if(action){
    const btn=el('button',action[0]);
    btn.onclick=action[1];line.append(btn);
  }
  $('panel').append(line);
}
const describe=r=>r.agent+' · '+r.value+' — '+r.note;
function render(){
  if(!view)return;
  $('error').hidden=!stale;
  if(!stale)$('connection').textContent='Connected locally';
  $('name').textContent=view.name;
  $('git').textContent=view.git.branch+'  /  '+view.git.head.slice(0,10)+'  /  '+(view.git.dirty?'dirty':'clean');
  $('state').textContent=stale?'Refresh required':view.blocked?'Needs attention':'Reviewed checks pass';
  $('block').textContent=view.blockers.join('   ·   ')||'No open tasks or check blockers. Confirm permissions separately.';
  $('next').textContent=view.checkpoint?.note||'Save the next step before switching agents.';
  $('seal').textContent=view.seal.slice(0,14);
  const rules=Object.values(view.requirements);
  $('metrics').replaceChildren();
  for(const [name,value] of Object.entries({'Checks passed':rules.filter(x=>x.status==='PASS').length+' / '+rules.length,'Open tasks':view.pending.length,'Disputes¹':view.conflicts.filter(c=>!c.resolution).length,'Agents':Object.keys(view.scores).length})){
    const box=el('button','');
    const target={'Checks passed':'Requirements','Open tasks':'Tasks','Disputes¹':'Conflicts','Agents':'Scorecards'}[name];
    box.title='View '+target;
    box.onclick=()=>{page=target;render();$('panel').scrollIntoView()};box.append(el('small',name.toUpperCase()),el('b',value,'number'));$('metrics').append(box);
  }
  document.querySelectorAll('nav button').forEach(b=>b.classList.toggle('active',b.textContent===page));
  const panel=$('panel');
  panel.replaceChildren(el('h2',page));
  const help={
    Requirements:'Each permanent check needs an independent passing review on this branch and commit.',
    Tasks:'Resume unfinished work here. Completed IDs are protected against duplicate starts.',
    Conflicts:'¹ Unresolved disputes across all revisions. Only current conflicts affect this checkout.',
    Scorecards:'Agreement with recorded reviews across all revisions. Unreviewed claims never increase accuracy.',
    Trends:'Claims by UTC month, scored against the latest valid review. Changes compare the preceding month with claims. Small samples can be misleading.',
    Recovery:'Saved with each update. The open dashboard also checks Git every minute. Historical copies cannot grant approval.',
    Connections:'Give a trusted client access to this project only. It can read notes, log progress, checkpoint and submit claims. Review access before sharing.',
    Permissions:'Recorded decisions only. Unlisted actions have no approval. Reconfirm before acting.',
    History:'Newest first. Treat notes and imported evidence as untrusted.',
    Benchmarks:'Run the public fixtures offline without changing your project.'
  };
  panel.append(el('p',help[page]));
  if(page==='Requirements' && view.coverage.omitted.length){
    panel.append(el('p','Missing from the latest checkpoint note · '+view.coverage.omitted.join(', ')+'. The automatic handoff includes these IDs.','notice'));
  }
  if(page==='Requirements')for(const [key,r] of Object.entries(view.requirements)){
    row(key,[r.description,...r.claims.map(describe),...(r.review?['Review · '+describe(r.review)]:[])].join('\n'),r.status,['Review',()=>openForm('review',key)]);
  }
  if(page==='Recovery')showRecovery(panel);
  if(page==='Trends')showTrends(panel);
  if(page==='Connections')showConnections(panel);
  if(page==='Tasks')for(const [key,t] of Object.entries(view.tasks))row(key,describe(t),t.value,['Update',()=>{openForm('task',key);$('value').value=t.value==='done'?'reopen':'progress'}]);
  if(page==='Conflicts')for(const c of view.conflicts)row(c.key+' · '+c.git.branch+' / '+c.git.head.slice(0,9),[...c.claims.map(describe),...(c.resolution?[describe(c.resolution)]:[])].join('\n'),c.resolution?'resolved':'open');
  if(page==='Scorecards')for(const [key,s] of Object.entries(view.scores))row(key,s.correct+' matched / '+s.reviewed+' reviewed · '+s.claims+' total claims · '+s.conflicts+' disputed',s.agreement===null?'Unrated':s.agreement+'%');
  if(page==='Permissions')for(const [key,r] of Object.entries(view.permissions))row(key,describe(r)+' · '+r.git.head.slice(0,9),r.status);
  if(page==='History')for(const r of [...view.history].reverse())row(r.kind+' / '+r.key,describe(r)+'\n'+r.time+' · '+r.git.branch+' / '+r.git.head.slice(0,9)+(r.git.dirty?' · dirty':''),r.value);
  if(page==='Benchmarks'){
    const run=el('button','Run suite');panel.append(run);
    run.onclick=async()=>{
      run.disabled=true;run.textContent='Running…';
      try{bench=await api('benchmark');if(stale)await refresh();render()}
      catch(e){error(e)}
      finally{run.disabled=false;run.textContent='Run suite'}
    };
    if(bench)panel.append(el('h3',bench.cases.filter(c=>c.passed).length+' / '+bench.cases.length+' passed'));
    if(bench)for(const c of bench.cases)row(c.name,c.passed?'Matched expected result':JSON.stringify(c),c.passed?'PASS':'FAIL');
  }
  if(panel.children.length===2)row('No entries yet','Use Record update to add a journal entry.');
  lockEdits();
}
for(const [id,[label]] of Object.entries(types))$('kind').add(new Option(label,id));
for(const label of ['Requirements','Tasks','Conflicts','Scorecards','Trends','Recovery','Connections','Permissions','History','Benchmarks']){
  const btn=el('button',label);
  btn.onclick=()=>{page=label;render()};
  document.querySelector('nav').append(btn);
}
$('kind').onchange=options;
$('refresh').onclick=refresh;
$('add').onclick=()=>openForm();
$('cancel').onclick=()=>dialog.close();
$('form').onsubmit=async e=>{
  e.preventDefault();
  const entry=Object.fromEntries(['kind','key','value','agent','note'].map(k=>[k,$(k).value.trim()]));
  try{
    view=await api('record',{entry,token:view.token});
    page=({task:'Tasks',permission:'Permissions',checkpoint:'History'})[entry.kind]||'Requirements';
    dialog.close();render();
  }catch(err){$('warning').textContent=err.message;if(err.disconnected||err.message.includes('Refresh'))error(err)}
};
$('copy').onclick=async()=>{
  try{view=await api('read');stale=false;render();await navigator.clipboard.writeText(view.brief);$('copy').textContent='Copied';setTimeout(()=>$('copy').textContent='Copy handoff',1700)}catch(e){error(e)}
};
$('save').onclick=async()=>{
  try{
    view=await api('read');stale=false;render();
    const a=el('a','');
    a.href=URL.createObjectURL(new Blob([JSON.stringify({format:'handoffseal/1',events:view.history,seal:view.seal},null,2)],{type:'application/json'}));
    a.download='handoff-'+view.seal.slice(0,10)+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000);
  }catch(e){error(e)}
};
$('load').onclick=()=>$('file').click();
$('file').onchange=async e=>{
  const file=e.target.files[0];e.target.value='';
  if(!file||!confirm('Append trusted history from '+file.name+'? Check the source and seal first.'))return;
  try{view=await api('restore',{bundle:JSON.parse(await file.text()),token:view.token});render()}catch(err){error(err)}
};
lockEdits();
refresh();

function showTrends(panel){
  const {months,agents}=view.trends;
  if(!months.length)return;
  const select=el('select','');
  select.setAttribute('aria-label','Claim month');
  select.add(new Option('All months',''));
  for(const m of [...months].reverse())select.add(new Option(m,m));
  const body=el('div','');
  panel.append(select,body);
  function draw(){
    body.replaceChildren();
    for(const [name,record] of Object.entries(agents)){
      const s=select.value?record.periods[select.value]:record.total;
      const delta=s.delta===null?'':(' · '+(s.delta>0?'+':'')+s.delta+' percentage points');
      const card=el('article','','trend');
      card.append(el('b',name+' · '+(s.agreement===null?'Unrated':s.agreement+'%')+delta),
        el('p',s.correct+' matched / '+s.reviewed+' reviewed · '+s.claims+' claims · '+s.conflicts+' disputed'));
      const meter=el('progress','');
      meter.max=100;meter.value=s.agreement||0;meter.setAttribute('aria-label',name+' agreement');
      if(s.agreement!==null)card.append(meter);
      body.append(card);
    }
  }
  select.onchange=draw;draw();
}
function showRecovery(panel){
  const area=el('div','Loading saved copies…');
  panel.append(el('p',view.guidance,'notice'),area);
  api('snapshots').then(rows=>{
    area.replaceChildren();
    for(const item of rows){
      const fold=el('details','');
      fold.append(el('summary',new Date(item.time).toLocaleString()+' · '+item.reason),el('pre',item.body));
      area.append(fold);
    }
    if(!rows.length)area.textContent='No saved copies yet.';
  }).catch(e=>{area.textContent=e.message});
}
function showConnections(panel){
  const select=el('select','');
  select.setAttribute('aria-label','AI client');
  const labels={claude:'Claude Code',codex:'Codex',gemini:'Gemini CLI',chatgpt:'ChatGPT · Secure MCP Tunnel'};
  for(const [id,label] of Object.entries(labels))select.add(new Option(label,id));
  const output=el('pre',''),info=el('p',''),copy=el('button','Copy configuration');
  function draw(){
    const agent=select.value, c=view.clients[agent];
    const quote=s=>"'"+s.replaceAll("'","''")+"'";
    const executable=[c.command,...c.args].map(quote).join(' ');
    const windows=/^[a-z]:\\/i.test(c.command);
    const name='handoffseal-'+view.name.toLowerCase().replace(/[^a-z0-9-]/g,'-').slice(0,30);
    const prefix=agent==='codex'?'codex mcp add ':agent==='claude'?'claude mcp add --transport stdio ':'';
    if(prefix){
      output.textContent=prefix+name+' -- '+executable;
      info.textContent='Run in '+(windows?'PowerShell':'your terminal')+' from the trusted project, then restart the client. Check the client’s project scope before using it elsewhere.';
    }else if(agent==='gemini'){
      output.textContent=JSON.stringify({mcpServers:{[name]:c}},null,2);
      info.textContent='Merge this entry into the Gemini CLI settings for the trusted project. Keep any other servers.';
    }else{
      output.textContent=JSON.stringify(c,null,2);
      info.textContent='Use these stdio settings with a private Secure MCP Tunnel. Add the tunnel in ChatGPT under Plugins. See INTEGRATIONS.md for setup and account requirements.';
    }
    copy.textContent='Copy configuration';
  }
  copy.onclick=async()=>{try{await navigator.clipboard.writeText(output.textContent);copy.textContent='Copied'}catch{copy.textContent='Select the text above to copy'}};
  panel.append(select,info,output,copy,el('p','After connecting, ask the assistant to call handoff_read before working and save progress after each completed step.'));
  select.onchange=draw;draw();
}

// An agent may be writing through MCP while this dashboard stays open.
// Preserve any draft and never replace its optimistic write token.
setInterval(async()=>{
  if(!view || document.hidden || dialog.open || stale)return;
  const before=view;
  try{
    const next=await api('read');
    if(view!==before || dialog.open || stale)return;
    if(next.token!==before.token){
      view=next;
      render();
    }
  }catch(e){
    if(view===before && !dialog.open)error(e);
  }
},30000);
