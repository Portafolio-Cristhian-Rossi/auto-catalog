"use strict";

// Lo común a las pantallas propias: la pantalla se dibuja entera a partir de un "estado";
// cada cambio se manda al programa, que responde cómo quedó, y se vuelve a dibujar.

// Los dibujos están en panel/_iconos.html.
const ic = (n) => `<svg class="ic" aria-hidden="true"><use href="#ic-${n}"/></svg>`;
const e = (s) => String(s).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);

// Nombre, color principal, del precio y del fondo.
const COMBINACIONES = [
  ["Clásico", "#d62828", "#bfe6fa", "#ffffff"], ["Mar", "#0b5f8d", "#ffe08a", "#ffffff"],
  ["Monte", "#2f6b3a", "#f3dfa2", "#ffffff"], ["Noche", "#f59f00", "#ffe08a", "#1d2126"],
  ["Arena", "#a4501f", "#f4d6b0", "#fbf6ee"], ["Sobrio", "#3d464b", "#e3e8ea", "#ffffff"],
];

// --- Una página del catálogo en la pantalla ---
// Va en un shadow DOM: su CSS y el de la pantalla no se mezclan. Devuelve el estilo y el
// cuerpo cuando las fotos están listas: así no parpadea.
async function armarHoja(texto, css = "") {
  const doc = new DOMParser().parseFromString(texto, "text/html");
  const estilo = document.createElement("style");
  estilo.textContent = [...doc.querySelectorAll("style")].map((s) => s.textContent).join("\n")
    .replace(":root {", ":host {").replace("\nbody {", "\n.cuerpo {") + ".cuerpo { transform-origin: 0 0; width: 210mm; }" + css;
  const cuerpo = document.createElement("div");
  cuerpo.className = `cuerpo ${doc.body.className}`;
  cuerpo.append(...[...doc.body.children].map((x) => document.importNode(x, true)));
  await Promise.race([
    Promise.all([...cuerpo.querySelectorAll("img")].map((i) => i.decode().catch(() => {}))),
    new Promise((listo) => setTimeout(listo, 1500)),
  ]);
  return [estilo, cuerpo];
}

// La página ocupa el ancho que haya.
function medirHoja(hoja) {
  const cuerpo = hoja.shadowRoot.querySelector(".cuerpo");
  if (!cuerpo?.offsetWidth) return;
  const zoom = hoja.clientWidth / cuerpo.offsetWidth;
  cuerpo.style.transform = `scale(${zoom})`;
  hoja.style.height = `${cuerpo.firstElementChild.offsetHeight * zoom}px`;
}

// direccion: a dónde se mandan los cambios, con ACCION en lugar del nombre de la acción.
// dibujar(): pone el html. recibir(estado): guarda el nuevo y devuelve el que había.
function crearPantalla({ direccion, dibujar, recibir }) {
  // --- Guardar ---
  let cola = Promise.resolve();

  // datos: un valor que es una lista viaja repetido. despues(antes, respuesta): si salió bien.
  function guardar(accion, datos = {}, despues) {
    const cuerpo = new FormData();
    for (const [clave, valor] of Object.entries(datos)) {
      for (const v of [valor].flat()) if (v !== null && v !== undefined) cuerpo.append(clave, v);
    }
    const token = document.querySelector("input[name=csrfmiddlewaretoken]").value;
    // De a uno: dos cambios seguidos no se pueden pisar.
    cola = cola.then(async () => {
      let respuesta, r;
      try {
        respuesta = await fetch(direccion.replace("ACCION", accion), {
          method: "POST", headers: { "X-CSRFToken": token }, body: cuerpo,
        });
        r = await respuesta.json();
      } catch {
        pintar();
        avisar("No se pudo guardar el cambio. Probá de nuevo.");
        return;
      }
      const antes = recibir(r.estado);
      if (respuesta.ok && despues) despues(antes, r);
      pintar();
      if (r.error || r.aviso) {
        avisar(r.error || r.aviso, r.deshacer && { texto: "Deshacer", icono: "deshacer", hacer: () => guardar("deshacer") });
      } else if (respuesta.ok) {
        // Lo último ya no es lo que ofrecía deshacer el aviso.
        document.querySelector(".aviso-flotante:has(button)")?.remove();
      }
    });
    return cola;
  }

  // --- Dibujar ---
  // Con el botón del mouse apretado no se redibuja: se perdería el clic o el arrastre.
  let apretado = false;
  let pendiente = false;
  let foco = "";
  addEventListener("pointerdown", () => { apretado = true; }, true);
  // Al arrastrar una foto no llega pointerup, sino dragend.
  for (const fin of ["pointerup", "pointercancel", "dragend"]) {
    addEventListener(fin, () => setTimeout(() => {
      apretado = false;
      if (pendiente) pintar();
    }), true);
  }

  function pintar() {
    pendiente = apretado;
    if (apretado) return;
    // Lo que se estaba escribiendo sigue como estaba.
    const activo = document.activeElement;
    const clave = activo?.dataset?.clave;
    const deTexto = clave && activo.matches("textarea, input:not([type=checkbox], [type=file], [type=date])");
    const escrito = deTexto && activo.value !== activo.defaultValue ? activo.value : null;
    const cursor = deTexto ? [activo.selectionStart, activo.selectionEnd] : null;
    dibujar();
    if (foco) {
      document.querySelector(foco)?.focus();
      foco = "";
      return;
    }
    const de = clave && document.querySelector(`[data-clave="${clave}"]`);
    if (!de || de === activo) return;
    if (escrito !== null) de.value = escrito;
    de.focus({ preventScroll: true });
    if (cursor) de.setSelectionRange(...cursor);
  }

  return {
    guardar,
    pintar,
    // Qué campo queda listo para escribir la próxima vez que se dibuje.
    enfocar(selector) { foco = selector; },
  };
}
