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
async function act(method, member){
  if(busy) return;
  const key = get("key").value;
  if(!key){get("key").focus(); notice.textContent="Enter the project admin key.";return;}
  if(!get("issued").hidden && !confirm("Clear the previously issued credentials and continue?")) return;
  if(method==="DELETE" && !confirm("Revoke login and triage access for "+member.username+"?"))return;
  busy=true;
  clearSecrets();
  notice.textContent="Working…";
  get("members").replaceChildren();
  try {
    const response=await fetch("/v1/members"+(member?"/"+member.id:""),{
      method, redirect:"error", headers:{"Authorization":"Bearer "+key,"Content-Type":"application/json"},
      body:method==="POST"?JSON.stringify({username:get("username").value,role:get("role").value}):undefined
    });
    if(!response.ok){notice.textContent=response.status===409?"Username unavailable.":"Request denied or unavailable. Check the admin key and reload members.";return;}
    if(method==="GET"){
      const members=await response.json();
      notice.textContent=members.length+" named members";
      for(const item of members){
        const row=document.createElement("div"), button=document.createElement("button");
        row.className="row";
        row.textContent=item.username+" · "+item.role;
        button.textContent="Revoke";
        button.onclick=()=>act("DELETE",item);
        row.append(button);
        get("members").append(row);
      }
      return;
    }
    if(method==="POST"){
      const data=await response.json();
      get("issued").querySelector("code").textContent="Username: "+data.username+"\nPassword: "+data.password+(data.triage_key?"\nTriage key: "+data.triage_key:"");
      get("issued").hidden=false;
      get("create").reset();
    }
    notice.textContent=method==="POST"?"Member created. Save credentials below.":"Access revoked.";
  }catch{notice.textContent="Unable to confirm the result. Reload members before retrying.";}
  finally{busy=false;}
}
get("list").onsubmit=e=>{e.preventDefault();act("GET");};
get("create").onsubmit=e=>{e.preventDefault();act("POST");};
