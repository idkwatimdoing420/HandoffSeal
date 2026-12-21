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
let readRequest=null, retryTimer=null, retryDelay=1000, writing=false, generation=0;
let draftToken=null, draftBlocked=false;
function el(tag,content,cls){
  const node=document.createElement(tag);
  node.textContent=content;
  if(cls) node.className=cls;
  return node;
}
async function api(op,extra={}){
  let res, data;
  try{
    res=await fetch('/api',{method:'POST',headers:{'Content-Type':'application/json','X-Session':secret},
      body:JSON.stringify({op,...extra}),signal:AbortSignal.timeout(20000)});
    data=await res.json();
  }catch{
    const err=new Error('Cannot reach HandoffSeal. Retrying journal reads automatically. If the desktop stopped, reopen the same project and use its new desk window. Check History before repeating any save.');
    err.disconnected=true;
    throw err;
  }
  if(!res.ok){
    const err=new Error(data.error||'Request failed');
    err.invalidSession=res.status===403;
    throw err;
  }
  return data;
}
function scheduleRetry(){
  if(retryTimer!==null)return;
  retryTimer=setTimeout(()=>{retryTimer=null;refresh()},retryDelay);
  retryDelay=Math.min(retryDelay*2,30000);
}
function stopRetry(){
  if(retryTimer!==null)clearTimeout(retryTimer);
  retryTimer=null;retryDelay=1000;
}
function error(e){
  stale=true;
  $('error').hidden=false;
  $('error').textContent=e.message;
  $('connection').textContent=e.disconnected?'Reconnecting…':e.invalidSession?'Reopen desktop':'Refresh required';
  lockEdits();
  $('state').textContent='Refresh required';
  if(e.disconnected)scheduleRetry();
  else if(e.invalidSession)stopRetry();
}
async function refresh(){
  if(writing)return false;
  if(readRequest)return readRequest;
  if(retryTimer!==null){clearTimeout(retryTimer);retryTimer=null}
  const started=generation;
  readRequest=(async()=>{
    try{
      const next=await api('read');
      if(writing||started!==generation)return false;
      const changed=!view||next.token!==view.token||stale;
      view=next;stale=false;stopRetry();
      if(dialog.open && draftToken!==next.token){
        draftBlocked=true;
        $('warning').textContent='The journal or checkout changed. Your draft is preserved. Cancel and review History before opening a new update.';
      }
      if(changed)render();
      else lockEdits();
      return true;
    }catch(e){if(!writing&&started===generation)error(e);return false}
    finally{readRequest=null}
  })();
  return readRequest;
}
function lockEdits(){
  document.querySelectorAll('#add,#load,#panel .row button').forEach(button=>{
    button.disabled=stale||writing;
    button.title=stale?'Refresh the project before editing':'';
  });
  $('form').querySelector('button.primary').disabled=stale||writing||draftBlocked;
  $('cancel').disabled=writing;
  $('copy').disabled=writing;
  $('save').disabled=writing;
}
function beginWrite(){
  if(stale||writing)return false;
  writing=true;generation++;lockEdits();return true;
}
function endWrite(){
  writing=false;lockEdits();
  if(stale)scheduleRetry();
}
function openForm(kind='require',key=''){
  if(stale||writing)return;
  draftToken=view.token;
  draftBlocked=false;
  $('kind').value=kind;
  options();
  $('key').value=key;
  $('agent').value='';
  $('note').value=$('warning').textContent='';
  dialog.showModal();
  lockEdits();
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
$('refresh').onclick=()=>refresh();
$('add').onclick=()=>openForm();
$('cancel').onclick=()=>dialog.close();
dialog.addEventListener('cancel',e=>{if(writing)e.preventDefault()});
$('form').onsubmit=async e=>{
  e.preventDefault();
  if(draftBlocked||!beginWrite())return;
  const entry=Object.fromEntries(['kind','key','value','agent','note'].map(k=>[k,$(k).value.trim()]));
  try{
    view=await api('record',{entry,token:draftToken});
    page=({task:'Tasks',permission:'Permissions',checkpoint:'History'})[entry.kind]||'Requirements';
    dialog.close();stale=false;stopRetry();render();
  }catch(err){
    $('warning').textContent=err.message;
    if(err.disconnected||err.invalidSession||err.message.includes('Refresh')){
      draftBlocked=true;
      $('warning').textContent='Save not confirmed. Your draft is preserved but cannot be resent. Cancel and check History before opening a new update.';
      error(err);
    }
  }finally{endWrite()}
};
$('copy').onclick=async()=>{
  if(!await refresh())return;
  try{await navigator.clipboard.writeText(view.brief);$('copy').textContent='Copied';setTimeout(()=>$('copy').textContent='Copy handoff',1700)}
  catch{$('copy').textContent='Clipboard unavailable'}
};
$('save').onclick=async()=>{
  if(!await refresh())return;
  const a=el('a','');
  a.href=URL.createObjectURL(new Blob([JSON.stringify({format:'handoffseal/1',events:view.history,seal:view.seal},null,2)],{type:'application/json'}));
  a.download='private-handoff-'+view.seal.slice(0,10)+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000);
};
$('load').onclick=()=>$('file').click();
$('file').onchange=async e=>{
  const file=e.target.files[0];e.target.value='';
  if(!file||stale||!confirm('Append trusted history from '+file.name+'? Check the source and seal first.'))return;
  const token=view.token;
  if(!beginWrite())return;
  try{view=await api('restore',{bundle:JSON.parse(await file.text()),token});stale=false;stopRetry();render()}
  catch(err){error(err)}
  finally{endWrite()}
};
lockEdits();
refresh();
window.addEventListener('online',()=>{if(stale)refresh()});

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
let selectedClient='claude', connectionCache=null, connectionRequest=null;
const approvedSetup=new Set();
function showConnections(panel){
  const select=el('select','');
  select.setAttribute('aria-label','AI client');
  const labels={claude:'Claude Code',codex:'Codex CLI',gemini:'Gemini CLI',chatgpt:'ChatGPT · Secure MCP Tunnel'};
  const guides={claude:'https://code.claude.com/docs/en/quickstart',codex:'https://developers.openai.com/codex/cli/',gemini:'https://geminicli.com/docs/get-started/installation/',chatgpt:'https://developers.openai.com/api/docs/guides/secure-mcp-tunnels'};
  for(const [id,label] of Object.entries(labels))select.add(new Option(label,id));
  select.value=selectedClient;
  const status=el('div','Checking local tools…'),steps=el('div',''),scan=el('button','Check again');
  const check=el('button','Test local bridge'),result=el('p','');
  status.setAttribute('aria-live','polite');
  result.setAttribute('role','status');
  let data=connectionCache;
  const quote=s=>"'"+s.replaceAll("'","''")+"'";
  function copy(label,text){
    const btn=el('button',label);
    btn.onclick=async()=>{try{await navigator.clipboard.writeText(text);btn.textContent='Copied'}catch{btn.textContent='Select the text above to copy'}};
    return btn;
  }
  function draw(){
    if(!data)return;
    const agent=select.value, c=view.clients[agent], d=data.profiles[agent], windows=data.windows;
    const name='handoffseal-'+data.key;
    const time=d.read?new Date(d.read.time).toLocaleString():'';
    const state=d.read?(d.read.seal===view.seal?'Read verified against current journal':'Read recorded · older journal'):(d.path?'Installed · not verified':'Not detected · not verified');
    status.replaceChildren(el('p',data.project),el('b',state),el('p',d.path?'Found '+d.program:d.program+' not found on this computer'),
      el('p',d.path||'Check installation or restart HandoffSeal after changing PATH.'),
      el('b',d.read?'Last handoff served · '+time:'No client read recorded'),
      el('p',d.read?'Journal '+d.read.seal.slice(0,14)+(d.read.seal===view.seal?' · latest journal':' · older journal')+' · Local activity under this profile does not confirm an account is online.':'A successful client request will appear here. Local tests are listed separately.'));
    steps.replaceChildren();
    const mode=data.privacy?.ai_sharing?.[agent]||'deny';
    const shareLabel={deny:'Denied',read:'Read-only', 'read-write':'Read and record'}[mode];
    const privacyBox=el('div','','notice');
    privacyBox.append(el('h3','Privacy & sharing'),el('b','AI-provider sharing: '+shareLabel),
      el('p','This decision applies only to this project and the selected profile. Sharing can send journal notes, Git state, tasks and evidence to the authorized client and its provider. A profile is not proof of the account identity.'),
      el('b','Public publication: disabled'),el('p','HandoffSeal never publishes project journals. Local handoff copies and bundles are private; do not upload them publicly. Revoking prevents new MCP requests but cannot recall data already shared.'));
    const choice=el('select','');
    choice.setAttribute('aria-label','AI sharing permission');
    for(const [v,label] of Object.entries({deny:'Deny / revoke',read:'Allow handoff reads only','read-write':'Allow reads and journal progress'}))choice.add(new Option(label,v));
    choice.value=mode;
    const apply=el('button','Set sharing permission');
    apply.onclick=async()=>{
      const requested=choice.value;
      if(!confirm((requested==='deny'?'Revoke AI sharing for ':'Allow '+(requested==='read'?'read-only handoff sharing with ':'handoff reads and journal recording by '))+labels[agent]+'? This is an explicit local decision for this project only. Public publication stays disabled.'))return;
      apply.disabled=true;select.disabled=true;
      try{
        const privacy=await api('privacy-change',{provider:agent,mode:requested,confirm:true});
        data.privacy=privacy;
        connectionCache=data;
        if(panel.contains(select))draw();
      }catch(e){result.textContent='Sharing decision not confirmed. Check again before connecting: '+e.message}
      finally{apply.disabled=false;select.disabled=false}
    };
    privacyBox.append(choice,apply);steps.append(privacyBox);
    if(view.name.startsWith('sample-'))steps.append(el('p','This is a practice project. Use Switch project in the desktop window before connecting your real work.','notice'));
    const guide=el('a',agent==='chatgpt'?'Open tunnel setup guide':'Open official installation guide');
    guide.href=guides[agent];guide.target='_blank';guide.rel='noopener noreferrer';
    steps.append(el('h3','1 · Prepare '+labels[agent]),guide);
    if(!d.path && agent!=='chatgpt' && windows){
      const install=agent==='claude'?(data.winget?'winget install --id Anthropic.ClaudeCode -e':''):
        data.npm?'npm.cmd install -g '+(agent==='codex'?'@openai/codex':'@google/gemini-cli'):
        data.winget?'winget install --id OpenJS.NodeJS.LTS -e':'';
      if(install){
        steps.append(el('p',install.includes('NodeJS')?'Install Node.js LTS first. Restart PowerShell and HandoffSeal, then check again for the client install command.':'Run in PowerShell, then sign in to the client and restart HandoffSeal.'),
          el('pre',install),copy('Copy install command',install));
      }
    }
    steps.append(el('h3','2 · Connect this project'));
    if(!approvedSetup.has(agent)){
      const connect=el('button','Connect '+labels[agent],'primary');
      connect.onclick=()=>{
        if(confirm('Continue setup for '+labels[agent]+' with this project only? The client may receive notes, Git state, tasks, permissions and evidence. This opens instructions; it does not authorize the provider or change client settings. Use Privacy & sharing to grant or revoke actual handoff access.')){
          approvedSetup.add(agent);draw();
        }
      };
      steps.append(el('p','Review the project and client first. HandoffSeal will not register a server, sign in or grant access automatically.'),connect);
      return;
    }
    const forget=el('button','Cancel connection setup');
    forget.onclick=()=>{approvedSetup.delete(agent);draw()};
    steps.append(forget);
    let command;
    if(agent==='chatgpt'){
      steps.append(el('p','Use this stdio command and argument array with an authorized Secure MCP Tunnel. Select the tunnel when adding a custom MCP server in ChatGPT. Keep credentials out of this dashboard.'));
      command=JSON.stringify(c,null,2);
    }else{
      const cd=(windows?'Set-Location -LiteralPath ':'cd ')+quote(data.project);
      const args=[...c.args];
      const prefix={codex:'codex mcp add ',claude:'claude mcp add --scope local --transport stdio ',gemini:'gemini mcp add --scope project '}[agent];
      const program=windows&&d.path&&d.path.toLowerCase().endsWith('.cmd')?prefix.replace(agent,agent+'.cmd'):prefix;
      if(agent==='gemini')args.unshift('--');
      command=cd+' && '+program+name+(agent==='gemini'?' ':' -- ')+[c.command,...args].map(quote).join(' ');
      if(windows)command='& { $ErrorActionPreference = "Stop"; '+cd+'; '+program+name+(agent==='gemini'?' ':' -- ')+[c.command,...args].map(quote).join(' ')+' }';
      steps.append(el('p','Run in '+(windows?'PowerShell':'a terminal')+' after installation. Restart the client. '+({claude:'Claude uses local project scope.',gemini:'Gemini saves project settings. Keep local paths out of commits.',codex:'Codex may share this server across projects. Only register if that access is appropriate.'})[agent]));
    }
    const prompt='Use the HandoffSeal server for '+view.name+'. Call handoff_read and report the project name, history seal and open tasks. Do not change anything.';
    steps.append(el('pre',command),copy('Copy configuration',command),el('h3','3 · Confirm from the client'),el('p',prompt),copy('Copy verification prompt',prompt),el('p','Set the local sharing permission to read-only or read and record first. Send the prompt in your chosen client, then click Check again. Compare the returned seal with the journal shown here.'));
  }
  async function loadStatus(){
    scan.disabled=true;
    try{
      if(!connectionRequest)connectionRequest=api('connections').finally(()=>{connectionRequest=null});
      data=connectionCache=await connectionRequest;
      if(panel.contains(select))draw();
    }
    catch(e){status.textContent=e.message;steps.replaceChildren();data=null}
    finally{scan.disabled=false}
  }
  select.onchange=()=>{selectedClient=select.value;result.textContent='';draw()};
  scan.onclick=loadStatus;
  check.onclick=async()=>{
    check.disabled=true;select.disabled=true;result.textContent='Testing local MCP…';
    try{await api('check-bridge',{agent:select.value});result.textContent='Local bridge passed. It has not sent your journal to a provider. Confirm the client separately in step 3.'}
    catch(e){result.textContent=e.message}
    finally{check.disabled=false;select.disabled=false}
  };
  panel.append(select,status,scan,check,result,steps);
  if(data)draw();else loadStatus();
}
// Poll fresh journal reads only. Never retry a journal write or replace a draft token.
setInterval(()=>{
  if(!document.hidden&&!writing&&!stale&&!dialog.open)refresh();
},30000);
