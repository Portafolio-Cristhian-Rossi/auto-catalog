"use strict";

// Partes de la bici: renombrar en el lugar y ordenar arrastrando (o con las flechas).
document.addEventListener("DOMContentLoaded", () => {
  const lista = document.getElementById("partes");

  async function guardar(url, datos) {
    const token = document.querySelector("input[name=csrfmiddlewaretoken]").value;
    let respuesta;
    try {
      respuesta = await fetch(url, { method: "POST", headers: { "X-CSRFToken": token }, body: new URLSearchParams(datos) });
    } catch {
      throw new Error("No se pudo guardar el cambio. Probá de nuevo.");
    }
    const r = await respuesta.json().catch(() => ({}));
    if (!respuesta.ok) throw new Error(r.error || "No se pudo guardar el cambio. Probá de nuevo.");
    return r;
  }

  // --- Nombres ---
  lista.addEventListener("keydown", (e) => {
    if (!e.target.matches("input.nombre-parte")) return;
    if (e.key === "Enter") e.target.blur();
    if (e.key === "Escape") { e.target.value = e.target.defaultValue; e.target.blur(); }
  });
  lista.addEventListener("change", (e) => {
    const campo = e.target;
    if (!campo.matches("input.nombre-parte")) return;
    guardar(campo.dataset.url, { nombre: campo.value })
      .then((r) => { campo.value = campo.defaultValue = r.nombre; avisar(`Guardado: ${r.nombre}`); })
      .catch((error) => { campo.value = campo.defaultValue; avisar(error.message); });
  });

  // --- Orden ---
  const foto = () => JSON.stringify([...lista.querySelectorAll("[data-parte]")].map(
    (p) => [p.dataset.parte, [...p.querySelectorAll("[data-hijo]")].map((h) => h.dataset.hijo)]));
  let guardado = foto();
  let cola = Promise.resolve();

  function guardarOrden() {
    const orden = foto();
    if (orden === guardado) return;
    guardado = orden;
    // De a uno: dos cambios seguidos no se pueden pisar.
    cola = cola.then(() => guardar(lista.dataset.ordenar, { orden }))
      .then((r) => {
        for (const [pk, n] of Object.entries(r.cantidades)) {
          lista.querySelector(`[data-parte="${pk}"] [data-cantidad]`).textContent = n;
        }
        avisar("Orden guardado");
      })
      .catch((error) => {  // vuelve a lo que está guardado de verdad
        avisar(error.message);
        setTimeout(() => location.reload(), 2500);
      });
  }

  function mover(pieza, y) {
    if (pieza.dataset.parte) {
      const otra = [...lista.children].find((p) => p !== pieza && y < medio(p));
      lista.insertBefore(pieza, otra || null);
      return;
    }
    const grupos = [...lista.children];
    const grupo = grupos.findLast((g) => y >= g.getBoundingClientRect().top) || grupos[0];
    const hijos = grupo.querySelector(".hijos");
    hijos.insertBefore(pieza, [...hijos.children].find((h) => h !== pieza && y < medio(h)) || null);
  }
  function medio(el) {
    const r = el.getBoundingClientRect();
    return r.top + r.height / 2;
  }

  lista.addEventListener("pointerdown", (e) => {
    const manija = e.target.closest(".manija");
    if (!manija || e.button) return;
    const pieza = manija.closest("[data-hijo], [data-parte]");
    const main = lista.closest("main");
    let y = e.clientY;
    let activo = false;
    // Cerca del borde, la pantalla se desplaza sola.
    const reloj = setInterval(() => {
      const r = main.getBoundingClientRect();
      const paso = y < r.top + 50 ? -14 : y > r.bottom - 50 ? 14 : 0;
      if (activo && paso) { main.scrollTop += paso; mover(pieza, y); }
    }, 30);
    const seguir = (ev) => {
      y = ev.clientY;
      if (!activo && Math.abs(y - e.clientY) < 4) return;
      if (!activo) {
        activo = true;
        // Las partes se achican a su título para poder moverlas entre sí.
        if (pieza.dataset.parte) lista.classList.add("moviendo-partes");
        pieza.classList.add("moviendo");
      }
      mover(pieza, y);
    };
    const soltar = () => {
      clearInterval(reloj);
      window.removeEventListener("pointermove", seguir);
      window.removeEventListener("pointerup", soltar);
      window.removeEventListener("pointercancel", soltar);
      lista.classList.remove("moviendo-partes");
      pieza.classList.remove("moviendo");
      if (activo) guardarOrden();
    };
    window.addEventListener("pointermove", seguir);
    window.addEventListener("pointerup", soltar);
    window.addEventListener("pointercancel", soltar);
  });

  lista.addEventListener("keydown", (e) => {
    const manija = e.target.closest(".manija");
    if (!manija || !["ArrowUp", "ArrowDown"].includes(e.key)) return;
    e.preventDefault();
    const pieza = manija.closest("[data-hijo], [data-parte]");
    const sube = e.key === "ArrowUp";
    const vecina = sube ? pieza.previousElementSibling : pieza.nextElementSibling;
    if (vecina) {
      vecina[sube ? "before" : "after"](pieza);
    } else if (pieza.dataset.hijo) {  // en la punta, pasa a la parte de al lado
      const grupo = pieza.closest("[data-parte]");
      const otro = sube ? grupo.previousElementSibling : grupo.nextElementSibling;
      if (!otro) return;
      otro.querySelector(".hijos")[sube ? "append" : "prepend"](pieza);
    }
    manija.focus();
    guardarOrden();
  });
});
