const $ = (selector) => document.querySelector(selector);
let isAdmin = false;
let replacementTarget = null;

function escapeHTML(value) {
  return String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}

async function api(url, options = {}) {
  const response = await fetch(url, { credentials: "same-origin", ...options });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = Array.isArray(data.detail) ? data.detail.map((item) => item.msg).join("；") : data.detail;
    throw new Error(detail || `请求失败 (${response.status})`);
  }
  return data;
}

function showResult(selector, message, kind = "success") {
  const box = $(selector);
  box.textContent = message;
  box.className = `result ${kind === "success" ? "" : kind}`;
  box.hidden = false;
}

function showTab(name) {
  document.querySelectorAll(".tab").forEach((button) => button.classList.toggle("active", button.dataset.tab === name));
  document.querySelectorAll(".panel").forEach((panel) => panel.classList.toggle("active", panel.id === `panel-${name}`));
  if (name === "admin" && isAdmin) refreshAdmin();
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function preview(inputSelector, imageSelector) {
  const input = $(inputSelector);
  const image = $(imageSelector);
  input.addEventListener("change", () => {
    if (!input.files?.[0]) return;
    if (image.dataset.objectUrl) URL.revokeObjectURL(image.dataset.objectUrl);
    const url = URL.createObjectURL(input.files[0]);
    image.src = url;
    image.dataset.objectUrl = url;
    image.hidden = false;
  });
}

function busy(button, value) {
  button.disabled = value;
  if (value) {
    button.dataset.original = button.innerHTML;
    button.textContent = "正在处理，请稍候…";
  } else if (button.dataset.original) {
    button.innerHTML = button.dataset.original;
  }
}

function setAdmin(value) {
  isAdmin = value;
  $("#login-card").hidden = value;
  $("#admin-dashboard").hidden = !value;
}

function localTime(isoText) {
  return new Date(isoText).toLocaleString("zh-CN", { hour12: false });
}

async function refreshAdmin() {
  try {
    const [people, records, stats] = await Promise.all([
      api("/api/admin/people"), api("/api/admin/records"), api("/api/admin/stats")
    ]);
    $("#stat-people").textContent = stats.people;
    $("#stat-today").textContent = stats.today;
    $("#stat-unknown").textContent = stats.unknown;
    $("#people-list").innerHTML = people.length ? people.map((p) => `
      <div class="person-row ${p.active ? "" : "inactive"}">
        <img src="${p.photo_url}" alt="${escapeHTML(p.name)} 的标准照片" loading="lazy">
        <div class="person-info"><strong>${escapeHTML(p.name)} ${p.active ? "" : "(已停用)"}</strong>
          <small>${escapeHTML(p.student_no)} · ${escapeHTML(p.department || "未填院系")}</small>
          <div class="person-actions"><button data-action="photo" data-id="${p.id}">更换照片</button>
            <button data-action="active" data-id="${p.id}" data-active="${p.active}" class="${p.active ? "danger" : ""}">${p.active ? "停用" : "启用"}</button></div>
        </div>
      </div>`).join("") : '<p class="empty">尚无录入人员。请切换到“人员注册”录入第一位人员。</p>';
    const labels = { accepted: "签到成功", duplicate: "今日已签到", unknown: "未识别" };
    $("#records-body").innerHTML = records.length ? records.map((r) => `
      <tr><td>${escapeHTML(localTime(r.created_at))}</td><td>${escapeHTML(r.name)}</td>
      <td>${escapeHTML(r.student_no)}</td><td><span class="badge ${r.status}">${labels[r.status] || escapeHTML(r.status)}</span></td>
      <td>${r.similarity === null ? "—" : escapeHTML(r.similarity)}</td></tr>`).join("") : '<tr><td colspan="5" class="empty">暂无签到记录</td></tr>';
  } catch (error) {
    if (error.message.includes("登录")) setAdmin(false);
    showResult("#admin-result", error.message, "error");
  }
}

document.querySelectorAll(".tab").forEach((button) => button.addEventListener("click", () => showTab(button.dataset.tab)));
preview("#checkin-photo", "#checkin-preview");
preview("#register-photo", "#register-preview");

$("#checkin-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = event.currentTarget.querySelector("button[type=submit]");
  const photo = $("#checkin-photo").files?.[0];
  if (!photo) return showResult("#checkin-result", "请先拍照", "error");
  const form = new FormData();
  form.append("photo", photo);
  busy(button, true);
  try {
    const result = await api("/api/checkin", { method: "POST", body: form });
    showResult("#checkin-result", result.message, result.status === "unknown" ? "error" : result.status === "duplicate" ? "info" : "success");
  } catch (error) {
    showResult("#checkin-result", error.message, "error");
  } finally {
    busy(button, false);
  }
});

$("#register-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const formElement = event.currentTarget;
  const button = formElement.querySelector("button[type=submit]");
  const form = new FormData(formElement);
  busy(button, true);
  try {
    const result = await api(isAdmin ? "/api/admin/people" : "/api/register", {
      method: "POST", body: form,
      headers: isAdmin ? { "X-Requested-With": "FaceCheckin" } : {}
    });
    showResult("#register-result", `${result.name}（${result.student_no}）注册成功。现在可以拍照签到。`);
    formElement.reset();
    $("#register-preview").hidden = true;
  } catch (error) {
    showResult("#register-result", error.message, "error");
  } finally {
    busy(button, false);
  }
});

$("#login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector("button[type=submit]");
  busy(button, true);
  try {
    await api("/api/login", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username: form.elements.namedItem("username").value, password: form.elements.namedItem("password").value }) });
    form.reset();
    setAdmin(true);
    await refreshAdmin();
  } catch (error) {
    showResult("#login-result", error.message, "error");
  } finally {
    busy(button, false);
  }
});

$("#logout-button").addEventListener("click", async () => {
  try {
    await api("/api/logout", { method: "POST", headers: { "X-Requested-With": "FaceCheckin" } });
    setAdmin(false);
  } catch (error) {
    showResult("#admin-result", error.message, "error");
  }
});

$("#refresh-button").addEventListener("click", refreshAdmin);
$("#people-list").addEventListener("click", async (event) => {
  const button = event.target.closest("button[data-action]");
  if (!button) return;
  if (button.dataset.action === "photo") {
    replacementTarget = button.dataset.id;
    $("#replacement-photo").click();
    return;
  }
  const active = button.dataset.active !== "true";
  if (!confirm(`确定${active ? "启用" : "停用"}这位人员吗？`)) return;
  try {
    await api(`/api/admin/people/${button.dataset.id}/active`, { method: "PATCH",
      headers: { "Content-Type": "application/json", "X-Requested-With": "FaceCheckin" }, body: JSON.stringify({ active }) });
    await refreshAdmin();
    showResult("#admin-result", active ? "人员已启用" : "人员已停用");
  } catch (error) {
    showResult("#admin-result", error.message, "error");
  }
});

$("#replacement-photo").addEventListener("change", async (event) => {
  const photo = event.target.files?.[0];
  if (!photo || !replacementTarget) return;
  const form = new FormData();
  form.append("photo", photo);
  try {
    const result = await api(`/api/admin/people/${replacementTarget}/photo`, {
      method: "POST", headers: { "X-Requested-With": "FaceCheckin" }, body: form
    });
    await refreshAdmin();
    showResult("#admin-result", result.message);
  } catch (error) {
    showResult("#admin-result", error.message, "error");
  } finally {
    event.target.value = "";
    replacementTarget = null;
  }
});

api("/api/me").then(() => setAdmin(true)).catch(() => setAdmin(false));
