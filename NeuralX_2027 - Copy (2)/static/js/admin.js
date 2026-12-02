window.addEventListener("nx-auth-ready",initAdmin);
async function initAdmin(){
  try{
    const me=await api("/api/me");
    if(!me.is_admin){document.getElementById("adminLogin").innerHTML='<p class="error">This Google account is not on the approved admin list.</p>';return;}
    document.getElementById("adminLogin").classList.add("hidden");document.getElementById("adminApp").classList.remove("hidden");loadAdmin();
  }catch(e){}
}
document.getElementById("loadTeams").onclick=loadAdmin;
async function loadAdmin(){try{const s=await api("/api/admin/stats");document.getElementById("stats").innerHTML=[["Registered teams",s.registered],["PPT submitted",s.ppt_uploaded],["Shortlisted",s.shortlisted],["Selected",s.selected],["Payment submitted",s.payment_submitted],["Attendance",s.attended]].map(x=>`<div class="stat"><small>${x[0]}</small><strong>${x[1]}</strong></div>`).join("");const {teams}=await api("/api/admin/teams");document.getElementById("teamsBody").innerHTML=teams.map(t=>`<tr><td><b>${t.team_code}</b><small>${t.created_at?new Date(t.created_at).toLocaleString():""}</small></td><td>${t.domain}<small>${t.problem_title||"No problem selected"}</small></td><td>${(t.members||[]).map(m=>`${m.name}<small>${m.reg_no} · ${m.email}</small>`).join("")}</td><td>${t.ppt_url?`<a target="_blank" href="${t.ppt_url}">View PPT ↗</a>`:"—"}</td><td>${t.payment_url?`<a target="_blank" href="${t.payment_url}">View proof ↗</a><small>UTR: ${t.utr_number||"—"}</small>`:"—"}</td><td><span class="tag">${t.status.replaceAll("_"," ")}</span><div class="action-stack"><button onclick="setStatus('${t.id}','shortlisted')">Shortlist</button><button onclick="setStatus('${t.id}','not_shortlisted')">Reject</button><button onclick="setStatus('${t.id}','selected')">Select</button><button onclick="setStatus('${t.id}','attended')">Attendance</button>${t.status==="payment_submitted"?`<button onclick="verify('${t.id}',true)">Verify payment</button><button onclick="verify('${t.id}',false)">Reject payment</button>`:""}</div></td></tr>`).join("");}catch(e){alert(e.message);}}
async function setStatus(id,status){if(!confirm(`Change team status to ${status.replaceAll("_"," ")}?`))return;try{await api(`/api/admin/teams/${id}/status`,{method:"POST",body:JSON.stringify({status})});loadAdmin();}catch(e){alert(e.message);}}
async function verify(id,approved){try{await api(`/api/admin/teams/${id}/payment-verify`,{method:"POST",body:JSON.stringify({approved})});loadAdmin();}catch(e){alert(e.message);}}
document.getElementById("sendBulk").onclick=async()=>{const m=document.getElementById("emailMsg");try{const r=await api("/api/admin/email",{method:"POST",body:JSON.stringify({group:document.getElementById("emailGroup").value,subject:document.getElementById("emailSubject").value,body:document.getElementById("emailBody").value})});m.textContent=`Sent: ${r.sent} · Failed: ${r.failed}`;}catch(e){m.textContent=e.message;}};
document.addEventListener("DOMContentLoaded", () => {
    const form = document.getElementById("certificateForm");

    if (!form) return;

    form.addEventListener("submit", async (event) => {
        event.preventDefault();

        const fileInput = document.getElementById("certificateFile");
        const message = document.getElementById("certificateMessage");

        const file = fileInput.files[0];

        if (!file) {
            message.textContent = "Please select a certificate PDF.";
            return;
        }

        const sessionResult = await supabaseClient.auth.getSession();
        const token = sessionResult.data.session?.access_token;

        if (!token) {
            message.textContent = "Please log in again.";
            return;
        }

        const formData = new FormData();
        formData.append("certificate", file);

        try {
            const response = await fetch(
                "/api/admin/upload-certificate",
                {
                    method: "POST",
                    headers: {
                        "Authorization": `Bearer ${token}`
                    },
                    body: formData
                }
            );

            const result = await response.json();

            message.textContent = result.success
                ? "E-Certificate uploaded successfully!"
                : result.error || "Upload failed.";

            if (result.success) {
                fileInput.value = "";
            }

        } catch (error) {
            message.textContent = "Unable to upload certificate.";
        }
    });
});
const templateForm = document.getElementById("templateForm");

if (templateForm) {
    templateForm.addEventListener("submit", async (event) => {
        event.preventDefault();

        const file = document.getElementById("templateFile").files[0];
        const message = document.getElementById("templateMessage");

        if (!file) return;

        const sessionResult = await supabaseClient.auth.getSession();
        const token = sessionResult.data.session?.access_token;

        const formData = new FormData();
        formData.append("template", file);

        try {
            const response = await fetch("/api/admin/upload-template", {
                method: "POST",
                headers: {
                    Authorization: `Bearer ${token}`
                },
                body: formData
            });

            const result = await response.json();

            message.textContent = result.success
                ? "PPT template uploaded successfully!"
                : result.error;

        } catch (error) {
            message.textContent = "Template upload failed.";
        }
    });
}
document.getElementById("paymentQRForm")?.addEventListener("submit", async function(e) {
    e.preventDefault();

    const file = document.getElementById("paymentQRFile").files[0];
    const message = document.getElementById("paymentQRMessage");

    if (!file) {
        message.textContent = "Please select a QR image.";
        return;
    }

    const { data: { session } } = await supabaseClient.auth.getSession();

    if (!session) {
        message.textContent = "Please login again.";
        return;
    }

    const formData = new FormData();
    formData.append("qr", file);

    try {
        const response = await fetch("/api/admin/upload-payment-qr", {
            method: "POST",
            headers: {
                "Authorization": `Bearer ${session.access_token}`
            },
            body: formData
        });

        const result = await response.json();

        message.textContent = result.message || result.error;

    } catch (error) {
        message.textContent = "Upload failed.";
    }
});