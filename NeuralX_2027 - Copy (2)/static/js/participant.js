const membersEl = document.getElementById("members");
let memberCount = 0;
function addMember() {
  if (memberCount >= 4) return;
  memberCount++;
  const n = memberCount;
  const div = document.createElement("div"); div.className="member-card"; div.dataset.member=n;
  div.innerHTML = `<div class="member-head"><b>Member ${n}</b>${n>2?'<button type="button" class="remove">Remove</button>':''}</div><div class="form-grid"><div><label>Full name</label><input name="name" required></div><div><label>Registration number</label><input name="reg_no" required></div><div><label>College name</label><input name="college" required></div><div><label>Mobile number</label><input name="mobile" required></div><div class="wide"><label>Email address</label><input name="email" type="email" required></div></div>`;
  div.querySelector(".remove")?.addEventListener("click",()=>{div.remove();memberCount--;renumber();});
  membersEl.appendChild(div); renumber();
}
function renumber(){[...membersEl.children].forEach((el,i)=>el.querySelector(".member-head b").textContent=`Member ${i+1}`);}
addMember(); addMember();
document.getElementById("addMember").onclick=addMember;
document.getElementById("registerTeam").onclick=async()=>{
  const msg=document.getElementById("registerMsg");
  try {
    const members=[...membersEl.children].map(el=>Object.fromEntries([...el.querySelectorAll("input")].map(i=>[i.name,i.value.trim()])));
    const data=await api("/api/teams",{method:"POST",body:JSON.stringify({domain:document.getElementById("domain").value,members})});
    msg.textContent=`Success! Your team code is ${data.team_code}. Confirmation email sent.`;
    loadMyTeams();
  } catch(e){msg.textContent=e.message;}
};
document.getElementById("refreshTeams").onclick=loadMyTeams;
window.addEventListener("nx-auth-ready",loadMyTeams);
async function loadMyTeams(){
  if(!nxSession)return;
  try {
    const {teams}=await api("/api/my-team");
    const box=document.getElementById("teamList");
    if(!teams.length){box.innerHTML='<p class="muted">No teams registered under this Google account yet.</p>';return;}
    box.innerHTML=teams.map(t=>`<div class="team-item"><div class="team-heading"><div><span class="eyebrow">${esc(t.team_code)}</span><h3>${esc(t.domain)}</h3></div><span class="tag">${esc(t.status.replaceAll("_"," "))}</span></div><p class="muted">${t.members.length} members · ${esc(t.problem?.title||"Problem statement not selected")}</p><div class="member-list">${t.members.map(m=>`<span>${esc(m.name)}</span>`).join("")}</div><div class="stage-actions"><div><label>Choose problem statement</label><select id="problem-${t.id}"><option value="">Loading problem statements…</option></select><button class="btn ghost small" onclick="chooseProblem('${t.id}')">Save problem</button></div><div><label>Upload first-round PPT (PPT/PPTX/PDF)</label><input type="file" id="ppt-${t.id}" accept=".ppt,.pptx,.pdf"><button class="btn primary small" onclick="uploadPpt('${t.id}')">Submit PPT</button></div>${["shortlisted","payment_submitted","selected"].includes(t.status)?`<div><label>Payment screenshot and UTR (₹400/team)</label><input id="utr-${t.id}" placeholder="UTR / reference number"><input type="file" id="pay-${t.id}" accept=".png,.jpg,.jpeg,.webp,.pdf"><button class="btn primary small" onclick="submitPayment('${t.id}')">Submit payment</button></div>`:""}</div></div>`).join("");
    loadProblems(teams);
  } catch(e){document.getElementById("teamList").textContent=e.message;}
}
async function loadProblems(teams){try{const {problems}=await api("/api/problems");teams.forEach(t=>{const s=document.getElementById("problem-"+t.id);if(!s)return;s.innerHTML='<option value="">Select problem statement</option>'+problems.map(p=>`<option value="${p.id}" ${t.problem_id===p.id?"selected":""}>${esc(p.title)} (${esc(p.domain||"All domains")})</option>`).join("");});}catch(e){}}
async function chooseProblem(id){try{await api(`/api/teams/${id}/problem`,{method:"POST",body:JSON.stringify({problem_id:document.getElementById("problem-"+id).value})});alert("Problem statement saved.");loadMyTeams();}catch(e){alert(e.message);}}
async function uploadPpt(id){try{const f=document.getElementById("ppt-"+id).files[0];const fd=new FormData();fd.append("ppt",f);await api(`/api/teams/${id}/ppt`,{method:"POST",body:fd});alert("PPT submitted.");loadMyTeams();}catch(e){alert(e.message);}}
async function submitPayment(id){try{const fd=new FormData();fd.append("utr",document.getElementById("utr-"+id).value);fd.append("screenshot",document.getElementById("pay-"+id).files[0]);await api(`/api/teams/${id}/payment`,{method:"POST",body:fd});alert("Payment details submitted.");loadMyTeams();}catch(e){alert(e.message);}}
function esc(s){return String(s||"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));}
document.addEventListener("DOMContentLoaded", () => {
    const button = document.getElementById("downloadCertificate");

    if (!button) return;

    button.addEventListener("click", async () => {
        const message = document.getElementById(
            "certificateDownloadMessage"
        );

        const sessionResult = await supabaseClient.auth.getSession();
        const token = sessionResult.data.session?.access_token;

        if (!token) {
            message.textContent = "Please log in again.";
            return;
        }

        try {
            const response = await fetch(
                "/api/certificate/download",
                {
                    headers: {
                        "Authorization": `Bearer ${token}`
                    }
                }
            );

            const result = await response.json();

            if (!response.ok) {
                message.textContent = result.error;
                return;
            }

            window.open(result.download_url, "_blank");

            message.textContent = "Your certificate is ready.";

        } catch (error) {
            message.textContent = "Unable to download certificate.";
        }
    });
});
const templateButton = document.getElementById("downloadTemplate");

if (templateButton) {
    templateButton.addEventListener("click", async () => {
        const message = document.getElementById("templateDownloadMessage");

        try {
            const response = await fetch("/api/template/download");
            const result = await response.json();

            if (!response.ok) {
                message.textContent = result.error;
                return;
            }

            window.open(result.download_url, "_blank");
            message.textContent = "Template download started.";

        } catch (error) {
            message.textContent = "Unable to download template.";
        }
    });
}
async function loadPaymentQR() {
    const container = document.getElementById("paymentQRContainer");

    if (!container) return;

    try {
        const response = await fetch("/api/payment/qr");
        const result = await response.json();

        if (result.uploaded && result.url) {
            container.innerHTML = `
                <img
                    src="${result.url}"
                    alt="NeuralX 2027 payment QR"
                    style="width:240px; max-width:100%; border-radius:12px;"
                >
            `;
        } else {
            container.innerHTML = `
                <div class="demo-qr">
                    <div class="demo-qr-pattern"></div>
                    <strong>DEMO QR</strong>
                    <p>Waiting for official payment QR</p>
                </div>
            `;
        }

    } catch (error) {
        container.textContent = "Unable to load payment QR.";
    }
}

loadPaymentQR();