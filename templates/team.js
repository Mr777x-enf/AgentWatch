const get = id => document.getElementById(id);
const notice = get("notice");
let busy = false;
function clearSecrets(){
  get("issued").hidden = true;
  get("issued").querySelector("code").textContent = "";
  get("key").value = "";
}
get("hide").onclick = clearSecrets;
window.addEventListener("pagehide",clearSecrets);
async function act(method, member, audit=false){
  if(busy) return;
  const key = get("key").value;
  if(!key){get("key").focus(); notice.textContent="Enter a project admin or team key.";return;}
  if(!get("issued").hidden && !confirm("Clear the previously issued credentials and continue?")) return;
  if(method==="DELETE" && !confirm("Revoke login and triage access for "+member.username+"?"))return;
  busy=true;
  clearSecrets();
  notice.textContent="Working…";
  get("members").replaceChildren();
  get("events").replaceChildren();
  get("audit").hidden=true;
  try {
    const response=await fetch(audit?"/v1/audit":"/v1/members"+(member?"/"+member.id:""),{
      method, redirect:"error", headers:{"Authorization":"Bearer "+key,"Content-Type":"application/json"},
      body:method==="POST"?JSON.stringify({username:get("username").value,role:get("role").value}):undefined
    });
    if(!response.ok){notice.textContent=response.status===409?"Username unavailable.":"Request denied or unavailable. Check the admin key and reload members.";return;}
    if(audit){
      const events=await response.json();
      const labels={"member.created":"Member created","member.revoked":"Member revoked","incident.triaged":"Incident triaged"};
      for(const event of events){
        const row=document.createElement("div");
        row.className="row";
        const title=document.createElement("b"), when=document.createElement("time"), detail=document.createElement("div");
        title.textContent=labels[event.action];
        when.dateTime=event.recorded;
        when.textContent=new Date(event.recorded).toUTCString();
        const actor=event.action==="incident.triaged"?"Developer ":"Team admin ";
        detail.textContent=(event.actor_id?actor+event.actor_id:"Project admin")+" → "+(event.member_role||"incident")+" "+event.target_id+(event.revision?" · revision "+event.revision:"");
        row.append(title,when,detail);
        get("events").append(row);
      }
      if(!events.length)get("events").textContent="No changes recorded yet.";
      notice.textContent=events.length+" audit events";
      get("audit").hidden=false;
      get("audit").querySelector("h2").focus();
      return;
    }
    if(method==="GET"){
      const members=await response.json();
      notice.textContent=members.length+" named members";
      for(const item of members){
        const row=document.createElement("div"), button=document.createElement("button");
        row.className="row";
        row.textContent=item.username+" · "+item.role+" · "+item.id;
        button.textContent="Revoke";
        button.onclick=()=>act("DELETE",item);
        row.append(button);
        get("members").append(row);
      }
      return;
    }
    if(method==="POST"){
      const data=await response.json();
      get("issued").querySelector("code").textContent="Username: "+data.username+"\nPassword: "+data.password+(data.triage_key?"\nTriage key: "+data.triage_key:"")+(data.team_key?"\nTeam key: "+data.team_key:"");
      get("issued").hidden=false;
      get("create").reset();
    }
    notice.textContent=method==="POST"?"Member created. Save credentials below.":"Access revoked.";
  }catch{notice.textContent="Unable to confirm the result. Reload members before retrying.";}
  finally{busy=false;}
}
get("list").onsubmit=e=>{e.preventDefault();act("GET");};
get("create").onsubmit=e=>{e.preventDefault();act("POST");};
get("load-audit").onclick=()=>act("GET",null,true);
