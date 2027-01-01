"use strict";

// Listas desplegables con imágenes (las del navegador solo muestran texto). Con el teclado:
// flechas, Inicio, Fin, Enter, Escape o las primeras letras de la opción.
// elegir(id, valor): se llama al elegir una opción.
function crearDesplegables(elegir) {
  const listas = {};    // id → { rotulo, opciones, valor }
  let abierta = null;   // { id, boton, ul, foco }
  let tecleado = "";
  let reloj;

  // opciones: [{ valor, texto, dibujo (html, opcional), cantidad (opcional) }]
  const cara = (o) => `${o.dibujo || ""}<span>${e(o.texto)}</span>${o.cantidad !== undefined ? `<b>${o.cantidad}</b>` : ""}`;

  function html(id, rotulo, opciones, valor) {
    listas[id] = { rotulo, opciones, valor };
    const o = opciones.find((x) => x.valor === valor) || opciones[0];
    return `<div class="desplegable-filtro"><button type="button" class="abre-lista${valor ? " puesto" : ""}" data-lista="${id}" data-clave="lista-${id}" role="combobox" aria-haspopup="listbox" aria-expanded="false" aria-label="${e(rotulo)}: ${e(o.texto)}">${cara(o)}${ic("abajo")}</button></div>`;
  }

  // Si la pantalla se volvió a dibujar, la lista ya no está.
  const actual = () => (abierta?.ul.isConnected ? abierta : null);

  function cerrar() {
    if (actual()) {
      abierta.ul.remove();
      abierta.boton.setAttribute("aria-expanded", "false");
      abierta.boton.removeAttribute("aria-activedescendant");
    }
    abierta = null;
  }

  function marcar(i) {
    abierta.foco = i;
    [...abierta.ul.children].forEach((li, n) => li.classList.toggle("foco", n === i));
    abierta.ul.children[i].scrollIntoView({ block: "nearest" });
    abierta.boton.setAttribute("aria-activedescendant", abierta.ul.children[i].id);
  }

  function abrir(boton) {
    cerrar();
    const id = boton.dataset.lista;
    const { rotulo, opciones, valor } = listas[id];
    const elegida = Math.max(0, opciones.findIndex((o) => o.valor === valor));
    const ul = document.createElement("ul");
    ul.id = `opciones-${id}`;
    ul.setAttribute("role", "listbox");
    ul.setAttribute("aria-label", rotulo);
    ul.innerHTML = opciones.map((o, i) =>
      `<li role="option" id="opcion-${id}-${i}" data-opcion="${i}" aria-selected="${i === elegida}">${cara(o)}</li>`).join("");
    boton.after(ul);
    boton.setAttribute("aria-expanded", "true");
    boton.setAttribute("aria-controls", ul.id);
    boton.focus();
    abierta = { id, boton, ul, foco: elegida };
    marcar(elegida);
  }

  function tomar(i) {
    const { id } = abierta;
    cerrar();
    elegir(id, listas[id].opciones[i].valor);
  }

  // El foco se queda en el botón.
  document.addEventListener("mousedown", (ev) => {
    if (ev.target.closest("[data-opcion]")) ev.preventDefault();
  });
  document.addEventListener("click", (ev) => {
    const opcion = ev.target.closest("[data-opcion]");
    const boton = ev.target.closest("[data-lista]");
    if (opcion && actual()) tomar(Number(opcion.dataset.opcion));
    else if (boton && actual()?.boton !== boton) abrir(boton);
    else cerrar();
  });
  document.addEventListener("mouseover", (ev) => {
    const opcion = ev.target.closest("[data-opcion]");
    if (opcion && actual() && Number(opcion.dataset.opcion) !== abierta.foco) {
      // Sin desplazar la lista: está a la vista, el mouse está encima.
      abierta.ul.children[abierta.foco].classList.remove("foco");
      abierta.foco = Number(opcion.dataset.opcion);
      opcion.classList.add("foco");
    }
  });

  document.addEventListener("keydown", (ev) => {
    const boton = ev.target.closest?.("[data-lista]");
    if (!boton || ev.ctrlKey || ev.altKey || ev.metaKey) return;
    if (actual()?.boton !== boton) {
      if (ev.key !== "ArrowDown" && ev.key !== "ArrowUp") return;
      ev.preventDefault();
      abrir(boton);
      return;
    }
    const { opciones } = listas[abierta.id];
    const ultima = opciones.length - 1;
    if (ev.key === "Tab") return cerrar();
    if (ev.key === "Escape") cerrar();
    else if (ev.key === "Enter" || (ev.key === " " && !tecleado)) tomar(abierta.foco);
    else if (ev.key === "ArrowDown") marcar(Math.min(ultima, abierta.foco + 1));
    else if (ev.key === "ArrowUp") marcar(Math.max(0, abierta.foco - 1));
    else if (ev.key === "Home") marcar(0);
    else if (ev.key === "End") marcar(ultima);
    else if (ev.key.length === 1) {
      tecleado += ev.key.toLowerCase();
      clearTimeout(reloj);
      reloj = setTimeout(() => { tecleado = ""; }, 700);
      const i = opciones.findIndex((o) => o.texto.toLowerCase().startsWith(tecleado));
      if (i >= 0) marcar(i);
    } else return;
    ev.preventDefault();
  });

  return html;
}
