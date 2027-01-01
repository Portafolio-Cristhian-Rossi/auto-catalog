"use strict";

// --- Recuadro para los "+" del admin -------------------------------------------------
// El admin los abre con window.open, pero la ventana de la app manda las ventanas nuevas
// al navegador. Se abren en un recuadro sobre la misma pantalla.
let recuadro = null;

window.open = function (direccion, nombre) {
  cerrarRecuadro();
  recuadro = document.createElement("dialog");
  recuadro.className = "recuadro";
  const cerrar = document.createElement("button");
  cerrar.type = "button";
  cerrar.className = "boton";
  cerrar.textContent = "Cerrar";
  cerrar.addEventListener("click", cerrarRecuadro);
  const marco = document.createElement("iframe");
  marco.name = nombre || "";
  marco.title = "Agregar o editar";
  marco.src = String(direccion);
  recuadro.append(cerrar, marco);
  document.body.append(recuadro);
  recuadro.showModal();
  return marco.contentWindow;
};

window.cerrarRecuadro = function () {
  if (recuadro) recuadro.remove();
  recuadro = null;
};

// --- Botones que tardan: se desactivan y dicen qué están haciendo ---------------------
document.addEventListener("submit", (e) => {
  const form = e.target;
  const pregunta = form.dataset.confirmar;
  if (pregunta && !confirm(pregunta)) {
    e.preventDefault();
    return;
  }
  const boton = e.submitter;
  const texto = form.dataset.ocupado || (boton && boton.dataset.ocupadoBoton);
  if (!boton || !texto) return;
  boton.dataset.antes = boton.textContent;
  boton.textContent = texto;
  // Después de enviar: un botón desactivado antes no viaja con el formulario.
  setTimeout(() => { boton.disabled = true; });
});

window.addEventListener("pageshow", () => {
  document.querySelectorAll("button[data-antes]").forEach((b) => {
    b.disabled = false;
    b.textContent = b.dataset.antes;
  });
});

// boton: { texto, hacer }, por ejemplo para deshacer.
function avisar(texto, boton) {
  document.querySelector(".aviso-flotante")?.remove();
  const aviso = document.createElement("div");
  aviso.className = "aviso-flotante";
  aviso.setAttribute("role", "status");
  aviso.textContent = texto;
  if (boton) {
    const b = document.createElement("button");
    b.type = "button";
    b.textContent = boton.texto;
    b.addEventListener("click", () => { aviso.remove(); boton.hacer(); });
    aviso.append(b);
  }
  // Un recuadro abierto tapa todo lo demás: el aviso va adentro.
  (document.querySelector("dialog[open]") || document.body).append(aviso);
  clearTimeout(avisar.reloj);
  avisar.reloj = setTimeout(() => aviso.remove(), boton ? 8000 : 4000);
}

function enviar(url, datos) {
  const token = document.querySelector("input[name=csrfmiddlewaretoken]").value;
  return fetch(url, { method: "POST", headers: { "X-CSRFToken": token }, body: new URLSearchParams(datos) })
    .then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); });
}

document.addEventListener("click", (e) => {
  const boton = e.target.closest("button");
  if (!boton) return;

  // Stock con un clic. Si no se pudo guardar, el botón queda como estaba.
  if (boton.matches(".stock")) {
    boton.disabled = true;
    enviar(boton.dataset.url, { en_stock: boton.dataset.hay === "1" ? "0" : "1" })
      .then((r) => {
        const nombre = boton.getAttribute("aria-label").replace(/: [^:]*$/, "");
        boton.dataset.hay = r.en_stock ? "1" : "0";
        boton.textContent = r.en_stock ? "Hay stock" : "Sin stock";
        boton.classList.toggle("no", !r.en_stock);
        boton.setAttribute("aria-label", `${nombre}: ${boton.textContent.toLowerCase()}`);
        const total = document.getElementById("menu-sin-stock");
        total.textContent = r.sin_stock;
        total.hidden = !r.sin_stock;
        avisar(`${nombre}: ${boton.textContent.toLowerCase()}`);
      })
      .catch(() => avisar("No se pudo guardar el cambio. Probá de nuevo."))
      .finally(() => { boton.disabled = false; });
  }

  if (boton.dataset.elegirCarpeta) {
    enviar(boton.dataset.elegirCarpeta, {})
      .then((r) => {
        if (!r.carpeta) return;
        boton.form.elements.carpeta.value = r.carpeta;
        boton.form.requestSubmit();
      })
      .catch(() => avisar("No se pudo abrir el cuadro. Escribí la ruta de la carpeta."));
  }
});

// --- Filtros de productos: buscar mantiene el filtro elegido, y la parte filtra sola ---
document.addEventListener("DOMContentLoaded", () => {
  const filtros = document.getElementById("filtros");
  if (!filtros) return;
  const elegido = () => filtros.querySelector(".chip[aria-pressed=true]");
  filtros.elements.parte.addEventListener("change", () => filtros.requestSubmit(elegido()));
  filtros.elements.q.addEventListener("keydown", (e) => {
    if (e.key !== "Enter") return;
    e.preventDefault();
    filtros.requestSubmit(elegido());
  });
});
