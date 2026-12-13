"use strict";

const $ = (id) => document.getElementById(id);
const statuses = { open: "Abierta", in_progress: "En curso", resolved: "Resuelta", closed: "Cerrada" };
const priorities = { low: "Baja", medium: "Media", high: "Alta", critical: "Crítica" };
const limit = 20;
let offset = 0;
let pageSize = 0;
let listFailed = false;
let selected = null;
let busy = false;
let commentsLoaded = false;
let users = [];
let activeUser = null;
const userStorageKey = "servicedesk.selectedUserId";

function message(id, text, error = false) {
  $(id).textContent = text;
  $(id).dataset.kind = error ? "error" : "info";
}

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function dateLabel(value) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "Fecha no disponible";
  return new Intl.DateTimeFormat("es", {
    dateStyle: "medium", timeStyle: "short", timeZoneName: undefined,
  }).format(date);
}

// A global operation lock prevents overlapping selection, navigation and writes.
// Every asynchronous path is awaited before unlocking, so an old selection cannot
// overwrite another editor or submit its drafts against a different incident.
function controls() {
  $("incident-fields").disabled = busy || activeUser === null;
  $("comment-fields").disabled = busy || selected === null || activeUser === null;
  $("change-user").disabled = busy;
  $("login-user").disabled = busy || users.length === 0;
  $("login-submit").disabled = busy || users.length === 0;
  $("retry-users").disabled = busy;
  for (const id of ["new-incident", "reload-incidents", "reload-comments"]) $(id).disabled = busy || activeUser === null;
  $("previous-page").disabled = busy || offset === 0;
  $("next-page").disabled = busy || listFailed || pageSize < limit;
  for (const button of $("incident-list").querySelectorAll("button")) {
    button.disabled = busy || activeUser === null;
    if (Number(button.dataset.incidentId) === selected) button.setAttribute("aria-current", "true");
    else button.removeAttribute("aria-current");
  }
  $("incident-form").setAttribute("aria-busy", String(busy));
}

async function run(operation) {
  if (busy) return;
  busy = true;
  controls();
  try {
    await operation();
  } catch (error) {
    message("feedback", error.message, true);
  } finally {
    busy = false;
    controls();
  }
}

async function request(path, method = "GET", body) {
  let response;
  try {
    response = await fetch(path, {
      method,
      credentials: "omit",
      cache: "no-store",
      headers: body === undefined ? { Accept: "application/json" } : {
        Accept: "application/json", "Content-Type": "application/json",
      },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new Error("Error de red: no se pudo contactar con la API. Comprueba la conexión y vuelve a intentarlo. Si estabas guardando, comprueba los datos antes de repetir: la respuesta podría haberse perdido.");
  }
  let text;
  try {
    text = await response.text();
  } catch {
    throw new Error("No se pudo leer la respuesta de la API. Comprueba los datos antes de repetir una escritura.");
  }
  let data;
  try { data = text ? JSON.parse(text) : null; } catch { data = null; }
  if (!response.ok) {
    const detail = data && data.detail !== undefined ? data.detail : text || response.statusText;
    throw new Error(`HTTP ${response.status}: ${typeof detail === "string" ? detail : JSON.stringify(detail)}`);
  }
  if (response.status === 204) return null;
  if (data === null) throw new Error("La API devolvió una respuesta JSON vacía o no válida.");
  return data;
}

function renderList(items) {
  $("incident-list").replaceChildren();
  for (const incident of items) {
    const button = element("button", undefined, "incident-item");
    button.type = "button";
    button.dataset.incidentId = String(incident.id);
    button.append(element("strong", `#${incident.id} · ${incident.title || "(Sin título)"}`));
    const meta = element("span", undefined, "item-meta");
    const status = element("span", statuses[incident.status], "status");
    status.dataset.status = incident.status;
    meta.append(status, element("span", `Prioridad ${priorities[incident.priority]}`));
    button.append(meta);
    button.addEventListener("click", () => run(() => openIncident(incident.id)));
    const item = element("li");
    item.append(button);
    $("incident-list").append(item);
  }
  controls();
}

async function loadList(targetOffset = offset) {
  message("list-feedback", "Cargando incidencias…");
  $("incident-list").setAttribute("aria-busy", "true");
  $("reload-incidents").hidden = true;
  try {
    const items = await request(`/api/incidents?offset=${targetOffset}&limit=${limit}`);
    offset = targetOffset;
    pageSize = items.length;
    listFailed = false;
    renderList(items);
    $("page-label").textContent = `Página ${Math.floor(offset / limit) + 1}`;
    message("list-feedback", items.length ? "" : offset === 0 ? "No hay incidencias." : "No hay incidencias en esta página. Puedes volver a la anterior.");
  } catch (error) {
    listFailed = true;
    message("list-feedback", `No se pudo actualizar el listado. ${error.message}`, true);
    $("reload-incidents").hidden = false;
  } finally {
    $("incident-list").setAttribute("aria-busy", "false");
  }
}

function editor(incident = null) {
  selected = incident ? incident.id : null;
  $("incident-title").value = incident ? incident.title : "";
  $("incident-description").value = incident ? incident.description : "";
  $("incident-priority").value = incident ? incident.priority : "medium";
  $("incident-status").value = incident ? incident.status : "open";
  $("editor-heading").textContent = incident ? `Incidencia #${incident.id}` : "Nueva incidencia";
  $("save-incident").textContent = incident ? "Guardar cambios" : "Crear incidencia";
  $("delete-incident").hidden = !incident;
  $("incident-meta").textContent = incident
    ? `Creada: ${dateLabel(incident.created_at)} · Actualizada: ${dateLabel(incident.updated_at)}. Fechas en tu zona horaria (${Intl.DateTimeFormat().resolvedOptions().timeZone}).`
    : "Introduce los datos de la nueva incidencia.";
  $("comments-section").hidden = !incident;
  $("comment-form").reset();
  $("comment-list").replaceChildren();
  commentsLoaded = false;
  $("reload-comments").hidden = true;
  message("comments-feedback", "");
  controls();
}

function appendComment(comment) {
  const item = element("li");
  item.dataset.commentId = String(comment.id);
  item.append(
    element("div", `#${comment.id} · ${users.find(user => user.id === comment.user_id)?.name || `Usuario #${comment.user_id}`} · ${dateLabel(comment.created_at)} (hora local)`, "hint"),
    element("p", comment.comment || "(Comentario vacío)", "comment-body"),
  );
  $("comment-list").append(item);
}

async function loadComments(id) {
  message("comments-feedback", "Cargando comentarios…");
  $("comment-list").setAttribute("aria-busy", "true");
  $("reload-comments").hidden = true;
  try {
    const comments = await request(`/api/incidents/${id}/comments`);
    $("comment-list").replaceChildren();
    for (const comment of comments) appendComment(comment);
    commentsLoaded = true;
    message("comments-feedback", comments.length ? "" : "Todavía no hay comentarios.");
  } catch (error) {
    commentsLoaded = false;
    message("comments-feedback", `No se pudieron cargar los comentarios. ${error.message}`, true);
    $("reload-comments").hidden = false;
  } finally {
    $("comment-list").setAttribute("aria-busy", "false");
  }
}

async function openIncident(id) {
  message("feedback", `Cargando incidencia #${id}…`);
  // Leave the previous editor intact if the detail request fails.
  const incident = await request(`/api/incidents/${id}`);
  editor(incident);
  message("feedback", "");
  await loadComments(id);
}

$("new-incident").addEventListener("click", () => {
  if (busy) return;
  editor();
  message("feedback", "");
  $("incident-title").focus();
});
$("previous-page").addEventListener("click", () => run(() => loadList(Math.max(0, offset - limit))));
$("next-page").addEventListener("click", () => run(() => loadList(offset + limit)));
$("reload-incidents").addEventListener("click", () => run(() => loadList()));
$("reload-comments").addEventListener("click", () => run(() => loadComments(selected)));

$("incident-form").addEventListener("submit", (event) => {
  event.preventDefault();
  if (busy) return;
  const id = selected;
  // PUT always carries all four fields; empty strings match the API contract.
  const payload = {
    title: $("incident-title").value,
    description: $("incident-description").value,
    priority: $("incident-priority").value,
    status: $("incident-status").value,
  };
  run(async () => {
    message("feedback", "Guardando incidencia…");
    const incident = await request(id === null ? "/api/incidents" : `/api/incidents/${id}`, id === null ? "POST" : "PUT", payload);
    // Updating metadata must not discard an unsent comment on an existing incident.
    const draftText = $("comment-text").value;
    editor(incident);
    if (id !== null) {
      $("comment-text").value = draftText;
    }
    message("feedback", `Incidencia #${incident.id} ${id === null ? "creada" : "guardada"}.`);
    await loadComments(incident.id);
    await loadList();
  });
});

$("comment-form").addEventListener("submit", (event) => {
  event.preventDefault();
  if (busy || selected === null || activeUser === null) return;
  const userId = activeUser.id;
  const id = selected;
  const payload = { user_id: userId, comment: $("comment-text").value };
  run(async () => {
    message("feedback", "Guardando comentario…");
    const comment = await request(`/api/incidents/${id}/comments`, "POST", payload);
    $("comment-text").value = "";
    message("feedback", `Comentario #${comment.id} añadido a la incidencia #${id}.`);
    if (commentsLoaded) {
      appendComment(comment);
      message("comments-feedback", "");
    } else await loadComments(id);
  });
});

$("delete-incident").addEventListener("click", () => {
  if (busy || selected === null) return;
  const id = selected;
  if (!window.confirm(`¿Eliminar la incidencia #${id} y todos sus comentarios? Esta acción no se puede deshacer. Los usuarios se conservarán.`)) return;
  run(async () => {
    message("feedback", "Eliminando incidencia…");
    await request(`/api/incidents/${id}`, "DELETE");
    editor();
    message("feedback", `Incidencia #${id} y sus comentarios eliminados. Los usuarios se conservan.`);
    await loadList();
  });
});

async function activateUser(user) {
  activeUser = user;
  try { sessionStorage.setItem(userStorageKey, String(user.id)); } catch { /* Optional tab preference. */ }
  $("active-user").textContent = `Usuario: ${user.name || "(Sin nombre)"}`;
  $("comment-author").textContent = `Comentar como ${user.name || "(Sin nombre)"}`;
  $("login-screen").hidden = true;
  $("app-screen").hidden = false;
  $("user-toolbar").hidden = false;
  await loadList();
}

async function loadUsers(restore = true) {
  message("login-feedback", "Cargando usuarios…");
  $("retry-users").hidden = true;
  try {
    users = await request("/api/users");
    $("login-user").replaceChildren();
    const placeholder = element("option", "Selecciona un usuario");
    placeholder.value = "";
    $("login-user").append(placeholder);
    for (const user of users) {
      const option = element("option", `${user.name || "(Sin nombre)"} (#${user.id})`);
      option.value = String(user.id);
      $("login-user").append(option);
    }
    let saved = null;
    if (restore) {
      try { saved = sessionStorage.getItem(userStorageKey); } catch { /* Storage may be disabled. */ }
    }
    const remembered = saved === null ? null : users.find(user => String(user.id) === saved);
    if (remembered) {
      await activateUser(remembered);
    } else {
      try { sessionStorage.removeItem(userStorageKey); } catch { /* Optional tab preference. */ }
      message("login-feedback", users.length ? "" : "No hay usuarios disponibles. Debe existir un usuario en la base de datos para poder seleccionarlo.");
      $("retry-users").hidden = users.length > 0;
    }
  } catch (error) {
    users = [];
    message("login-feedback", `No se pudieron cargar los usuarios. ${error.message}`, true);
    $("retry-users").hidden = false;
  }
}

$("login-form").addEventListener("submit", event => {
  event.preventDefault();
  if (busy) return;
  const user = users.find(item => String(item.id) === $("login-user").value);
  if (!user) {
    message("login-feedback", "Selecciona un usuario existente.", true);
    return;
  }
  run(() => activateUser(user));
});
$("retry-users").addEventListener("click", () => run(() => loadUsers()));
$("change-user").addEventListener("click", () => {
  if (busy) return;
  activeUser = null;
  try { sessionStorage.removeItem(userStorageKey); } catch { /* Optional tab preference. */ }
  editor();
  offset = 0;
  message("feedback", "");
  $("app-screen").hidden = true;
  $("user-toolbar").hidden = true;
  $("login-screen").hidden = false;
  run(() => loadUsers(false));
});

editor();
run(() => loadUsers());
