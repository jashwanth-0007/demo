let nxSupabase = null, nxSession = null;
if (window.NX_SUPABASE_URL && !window.NX_SUPABASE_URL.startsWith("YOUR_")) {
  nxSupabase = window.supabase.createClient(window.NX_SUPABASE_URL, window.NX_SUPABASE_ANON_KEY);
  nxSupabase.auth.getSession().then(({data}) => { nxSession = data.session; updateAuthUI(); });
  nxSupabase.auth.onAuthStateChange((_event, session) => { nxSession = session; updateAuthUI(); });
}
function updateAuthUI() {
  const signed = !!nxSession;
  document.getElementById("signOut")?.classList.toggle("hidden", !signed);
  document.getElementById("authBox")?.classList.toggle("hidden", signed);
  document.getElementById("participantApp")?.classList.toggle("hidden", !signed);
  if (signed) { window.dispatchEvent(new Event("nx-auth-ready")); }
}
async function signIn() {
  if (!nxSupabase) return alert("Add your Supabase URL and anon/publishable key in static/js/config.js first.");
  const {error} = await nxSupabase.auth.signInWithOAuth({provider:"google", options:{redirectTo:window.location.origin + window.location.pathname}});
  if (error) alert(error.message);
}
document.getElementById("signOut")?.addEventListener("click", async e => { e.preventDefault(); await nxSupabase.auth.signOut(); location.href="/"; });
async function api(path, options={}) {
  if (!nxSession) throw new Error("Please sign in first.");
  const headers = {...(options.headers||{}), "Authorization":"Bearer " + nxSession.access_token};
  if (!(options.body instanceof FormData) && options.body) headers["Content-Type"]="application/json";
  const res = await fetch(path, {...options, headers});
  const data = await res.json();
  if (!res.ok || data.ok === false) throw new Error(data.error || "Request failed");
  return data;
}
