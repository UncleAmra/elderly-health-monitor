// Dashboard: reads data from the backend API, never from the database directly.
//   GET /api/devices                 -> [{device_id, last_seen}]
//   GET /api/devices/<id>/vitals     -> [{received_at, heart_rate, fall, motion, ...}]
const STALE_SECONDS = 30;   // no data for 30 s -> show as offline
const REFRESH_MS = 5000;

let selected = null;

function text(v) {
  return String(v).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function age(ts) {
  return (Date.now() - new Date(ts).getTime()) / 1000;
}

async function getJSON(url) {
  const r = await fetch(url, { credentials: "same-origin" });
  if (r.status === 401) { location.href = "/login"; throw new Error("not logged in"); }
  if (!r.ok) throw new Error(`${url} -> HTTP ${r.status}`);
  return r.json();
}

async function loadDevices() {
  const devices = await getJSON("/api/devices");
  const body = document.getElementById("devices");
  if (!devices.length) { body.innerHTML = '<tr><td colspan="3">尚無裝置</td></tr>'; return; }
  body.innerHTML = devices.map(d => {
    const stale = age(d.last_seen) > STALE_SECONDS;
    return `<tr data-id="${text(d.device_id)}">
      <td>${text(d.device_id)}</td>
      <td>${text(new Date(d.last_seen).toLocaleString())}</td>
      <td class="${stale ? "stale" : "ok"}">${stale ? "離線 / 無回應" : "正常"}</td>
    </tr>`;
  }).join("");
  body.querySelectorAll("tr").forEach(tr =>
    tr.addEventListener("click", () => { selected = tr.dataset.id; loadVitals(); }));
}

async function loadVitals() {
  if (!selected) return;
  document.getElementById("vitals-device").textContent = `– ${selected}`;
  const rows = await getJSON(`/api/devices/${encodeURIComponent(selected)}/vitals`);
  document.getElementById("vitals").innerHTML = rows.slice(0, 20).map(v => `<tr>
      <td>${text(new Date(v.received_at).toLocaleString())}</td>
      <td class="${v.heart_rate > 120 || v.heart_rate < 50 ? "alert" : ""}">${text(v.heart_rate)}</td>
      <td class="${v.fall ? "alert" : ""}">${v.fall ? "是" : "否"}</td>
      <td>${v.motion ? "有" : "無"}</td>
    </tr>`).join("") || '<tr><td colspan="4">無資料</td></tr>';
}

async function refresh() {
  const err = document.getElementById("error");
  try {
    await loadDevices();
    await loadVitals();
    err.hidden = true;
    document.getElementById("updated").textContent = `更新於 ${new Date().toLocaleTimeString()}`;
  } catch (e) {
    err.textContent = `無法取得資料：${e.message}`;
    err.hidden = false;
  }
}

refresh();
setInterval(refresh, REFRESH_MS);
