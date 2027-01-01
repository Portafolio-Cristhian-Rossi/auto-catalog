"use strict";

// Estructura. La pantalla se dibuja entera a partir de "estado"; cada cambio se manda al
// programa, que responde cómo quedó, y se vuelve a dibujar.
document.addEventListener("DOMContentLoaded", () => {
  const raiz = document.getElementById("estructura");
  const galeria = document.getElementById("galeria");
  const pantalla = raiz.dataset.pantalla;
  let estado = JSON.parse(document.getElementById("estado").textContent);
  let elegida = pantalla === "partes" ? Number(new URLSearchParams(location.search).get("parte")) : null;
  let abierto = false;  // el desplegable de "Agregar recuadro"

  const ICONOS = {
    mas: '<path d="M12 5v14M5 12h14"/>',
    imagen: '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="8.5" cy="9.5" r="1.5"/><path d="M21 16l-5-5L5 20"/>',
    subir: '<path d="M12 16V4M7 9l5-5 5 5M4 20h16"/>',
    arriba: '<path d="M6 15l6-6 6 6"/>',
    abajo: '<path d="M6 9l6 6 6-6"/>',
    volver: '<path d="M19 12H5M11 6l-6 6 6 6"/>',
    borrar: '<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v5M14 11v5"/>',
    sacar: '<path d="M3 3l18 18M10 5.2A10 10 0 0 1 12 5c5 0 8.5 4.5 9.5 7a13 13 0 0 1-2.8 3.9M6.5 6.7A13.5 13.5 0 0 0 2.5 12c1 2.5 4.5 7 9.5 7a10 10 0 0 0 5-1.4M10 10a3 3 0 0 0 4 4"/>',
    poner: '<path d="M2.5 12c1-2.5 4.5-7 9.5-7s8.5 4.5 9.5 7c-1 2.5-4.5 7-9.5 7s-8.5-4.5-9.5-7z"/><circle cx="12" cy="12" r="3"/>',
    listo: '<path d="M5 12l5 5 9-10"/>',
  };
  const ic = (n) => `<svg class="ic" viewBox="0 0 24 24" aria-hidden="true">${ICONOS[n]}</svg>`;
  const e = (s) => String(s).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
  const parte = (id) => estado.partes.find((p) => p.id === id);
  const productos = (n) => `${n} producto${n === 1 ? "" : "s"}`;
  const total = (p) => p.tipos.reduce((suma, t) => suma + t.cantidad, 0);
  const lim = (v) => Math.max(0, Math.min(100, v));

  // --- Guardar ---
  let cola = Promise.resolve();
  function guardar(accion, datos = {}, despues) {
    const cuerpo = new FormData();
    for (const [k, v] of Object.entries(datos)) if (v !== null && v !== undefined) cuerpo.append(k, v);
    const token = document.querySelector("input[name=csrfmiddlewaretoken]").value;
    // De a uno: dos cambios seguidos no se pueden pisar.
    cola = cola.then(async () => {
      let respuesta, r;
      try {
        respuesta = await fetch(raiz.dataset.accion.replace("ACCION", accion), {
          method: "POST", headers: { "X-CSRFToken": token }, body: cuerpo,
        });
        r = await respuesta.json();
      } catch {
        pintar();
        avisar("No se pudo guardar el cambio. Probá de nuevo.");
        return;
      }
      const antes = estado;
      estado = r.estado;
      if (respuesta.ok && despues) despues(antes);
      pintar();
      if (r.error || r.aviso) {
        avisar(r.error || r.aviso, r.deshacer && { texto: "Deshacer", hacer: () => guardar("deshacer") });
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
  let enfocar = "";  // qué campo queda listo para escribir después de dibujar
  addEventListener("pointerdown", () => { apretado = true; }, true);
  for (const fin of ["pointerup", "pointercancel"]) {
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
    const escrito = clave && activo.matches("input:not([type=checkbox], [type=file])") && activo.value !== activo.defaultValue
      ? activo.value : null;
    raiz.innerHTML = { bici, partes, marcas }[pantalla]();
    if (galeria.open) galeria.innerHTML = dibujos();
    if (enfocar) {
      raiz.querySelector(enfocar)?.focus();
      enfocar = "";
      return;
    }
    const de = clave && document.querySelector(`[data-clave="${clave}"]`);
    if (!de) return;
    if (escrito !== null) de.value = escrito;
    de.focus({ preventScroll: true });
  }

  const nombre = (clase, o, estilo = "nombre-editable") =>
    `<input class="${estilo}" value="${e(o.nombre)}" maxlength="${clase === "marca" ? 60 : 80}" aria-label="Nombre de ${e(o.nombre)}" data-clase="${clase}" data-id="${o.id}" data-clave="${clase}-${o.id}">`;
  const borrar = (clase, o, motivo) =>
    `<button class="icono borra" data-borrar="${clase}" data-id="${o.id}" aria-label="Borrar ${e(o.nombre)}" title="${motivo || "Borrar"}"${motivo ? " disabled" : ""}>${ic("borrar")}</button>`;
  const flechas = (clase, o, i, lista) => [["arriba", "Subir", i === 0], ["abajo", "Bajar", i === lista.length - 1]]
    .map(([hacia, texto, punta]) => `<button class="icono" data-mover="${hacia}" data-clase="${clase}" data-id="${o.id}" data-clave="${hacia}-${clase}-${o.id}" aria-label="${texto} ${e(o.nombre)}" title="${texto}"${punta ? " disabled" : ""}>${ic(hacia)}</button>`).join("");
  const agregar = (clase, ayuda, extra = "") =>
    `<form class="agregar" data-agregar="${clase}"${extra}><input class="campo" name="nombre" required maxlength="${clase === "marca" ? 60 : 80}" placeholder="${e(ayuda)}" aria-label="${e(ayuda)}" data-clave="nuevo-${clase}"><button class="boton">${ic("mas")}Agregar</button></form>`;
  const conProductos = (n) => (n ? "No se puede borrar: tiene productos" : "");

  function bici() {
    const d = estado.dibujos.find((x) => x.id === estado.en_uso);
    const en = estado.partes.filter((p) => p.recuadro);
    const fuera = estado.partes.filter((p) => !p.recuadro);
    const p = parte(elegida);
    const sel = (x) => (x.id === elegida ? " elegido" : "");
    return `<div class="con-ficha"><div>
      <div class="lienzo" style="aspect-ratio:${d.proporcion};max-width:calc((100vh - 170px) * ${d.proporcion})">
        <img class="dibujo" src="${e(d.url)}" alt="">
        <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">${en.filter((x) => x.recuadro.px !== null).map((x) =>
          `<line data-linea="${x.id}" class="${sel(x)}" x1="${x.recuadro.px}" y1="${x.recuadro.py}" x2="${x.recuadro.x}" y2="${x.recuadro.y}"/>`).join("")}</svg>
        ${en.map((x) => `${x.recuadro.px !== null ? `<button class="punto${sel(x)}" data-punto="${x.id}" data-clave="punto-${x.id}" aria-label="Punto de ${e(x.nombre)} (se mueve con las flechas)" style="left:${x.recuadro.px}%;top:${x.recuadro.py}%"></button>` : ""}
        <button class="recuadro-bici${sel(x)}" data-recuadro="${x.id}" data-clave="recuadro-${x.id}" style="left:${x.recuadro.x}%;top:${x.recuadro.y}%">${x.foto ? `<img src="${e(x.foto)}" alt="">` : ""}<b>${estado.partes.indexOf(x) + 1}</b><span>${e(x.nombre)}</span></button>`).join("")}
      </div>
      <div class="pie-lienzo"><button class="boton" data-galeria>${ic("imagen")}Cambiar dibujo</button><span class="suave">Arrastrá los recuadros y los puntos.</span></div>
    </div><div>
      <div class="desplegable"><button class="boton principal" data-desplegar aria-expanded="${abierto}">${ic("mas")}Agregar recuadro</button>
      ${abierto ? `<div class="opciones">${fuera.length ? `<p>Partes que no están en la bici</p>${fuera.map((x) => `<button class="opcion" data-poner="${x.id}">${ic("poner")}${e(x.nombre)} <span class="suave">${productos(total(x))}</span></button>`).join("")}<hr>` : ""}<p>Parte nueva</p>${agregar("parte", "Ej.: Suspensión", " data-ubicar")}</div>` : ""}</div>
      <aside class="ficha-parte">${p ? ficha(p) : lista()}</aside>
    </div></div>`;
  }

  function lista() {
    return `<h2>Partes</h2><p class="suave">En este orden salen en el catálogo. Elegí una para editarla.</p>
      <ul class="lista-partes">${estado.partes.map((p, i, todas) => `<li><button class="ir" data-elegir="${p.id}">${i + 1}. ${e(p.nombre)}</button>${p.recuadro ? "" : '<span class="ojo">fuera de la bici</span>'}${flechas("parte", p, i, todas)}</li>`).join("")}</ul>`;
  }

  function ficha(p) {
    const n = total(p);
    return `<button class="icono volver" data-elegir="">${ic("volver")}Todas las partes</button>
      <p><b>Nombre</b></p>${nombre("parte", p, "campo")}
      <section><h2>Tipos de pieza</h2>${p.tipos.map((t) => `<div class="fila-tipo">${nombre("tipo", t)}<span class="suave" title="productos">${t.cantidad}</span>${borrar("tipo", t, conProductos(t.cantidad))}</div>`).join("")}${agregar("tipo", "Tipo nuevo")}</section>
      <section><h2>En la bici</h2>${p.recuadro
        ? `<label class="tilde"><input type="checkbox" data-linea-de="${p.id}" data-clave="linea-${p.id}"${p.recuadro.px !== null ? " checked" : ""}> Línea hasta una parte de la imagen</label><button class="boton" data-sacar="${p.id}">${ic("sacar")}Sacar de la imagen</button>`
        : `<p class="suave">No tiene recuadro. Igual sale en el catálogo y en la lista del índice.</p><button class="boton" data-poner="${p.id}">${ic("poner")}Mostrar en la imagen</button>`}</section>
      <section><button class="icono borra" data-borrar="parte" data-id="${p.id}"${n ? " disabled" : ""}>${ic("borrar")}Borrar esta parte</button>${n ? `<p class="suave">No se puede borrar: tiene ${productos(n)}.</p>` : ""}</section>`;
  }

  function partes() {
    const p = parte(elegida) || estado.partes[0];
    elegida = p ? p.id : null;
    return `<div class="dos-columnas"><div><h2>Partes de la bici</h2><p class="suave">Son las secciones del catálogo, en este orden.</p>
      <ul class="lista-partes">${estado.partes.map((x, i, todas) => `<li${x === p ? ' class="elegida"' : ""}><button class="ir" data-elegir="${x.id}"${x === p ? ' aria-current="true"' : ""}>${i + 1}. ${e(x.nombre)} <span class="suave">${x.tipos.length} tipo${x.tipos.length === 1 ? "" : "s"}</span></button>${flechas("parte", x, i, todas)}</li>`).join("")}</ul>${agregar("parte", "Parte nueva")}</div>
      <div>${p ? `<p class="suave">Parte elegida</p><div class="fila-tipo titulo">${nombre("parte", p)}${borrar("parte", p, conProductos(total(p)))}</div>
      <h2>Tipos de pieza</h2><p class="suave">Cada producto pertenece a uno de estos tipos.</p>
      ${p.tipos.map((t, i, todos) => `<div class="fila-tipo">${nombre("tipo", t)}<span class="suave">${productos(t.cantidad)}</span><a href="${e(t.medidas)}">Medidas</a><select data-pasar="${t.id}" aria-label="Pasar ${e(t.nombre)} a otra parte"><option value="">Pasar a…</option>${estado.partes.filter((x) => x !== p).map((x) => `<option value="${x.id}">${e(x.nombre)}</option>`).join("")}</select>${flechas("tipo", t, i, todos)}${borrar("tipo", t, conProductos(t.cantidad))}</div>`).join("") || '<p class="suave">Todavía no tiene tipos.</p>'}${agregar("tipo", `Tipo nuevo de ${p.nombre}`)}` : ""}</div></div>`;
  }

  function marcas() {
    return `<div class="marcas"><p class="suave">El logo sale en cada producto y en la portada del catálogo.</p>
      ${estado.marcas.map((m) => `<div class="fila-tipo"><span class="logo">${m.logo ? `<img src="${e(m.logo)}" alt="">` : "Sin logo"}</span>${nombre("marca", m)}<span class="suave">${productos(m.cantidad)}</span>
        ${m.logo ? `<button class="icono" data-quitar-logo="${m.id}">Quitar logo</button>` : ""}<label class="boton">${ic("subir")}${m.logo ? "Cambiar logo" : "Subir logo"}<input type="file" data-logo="${m.id}" accept=".png,.jpg,.jpeg,.webp"></label>${borrar("marca", m, conProductos(m.cantidad))}</div>`).join("")}${agregar("marca", "Marca nueva")}</div>`;
  }

  function dibujos() {
    return `<div class="cabecera"><h2>Dibujos de la bici</h2><button class="boton" data-cerrar>Listo</button></div><p class="suave">Cada dibujo recuerda dónde pusiste los recuadros.</p>
      <div class="dibujos">${estado.dibujos.map((d) => {
        const usa = d.id === estado.en_uso;
        return `<div class="un-dibujo${usa ? " elegido" : ""}"><button class="ver" data-usar="${d.id}" aria-label="Usar ${e(d.nombre)}"><img src="${e(d.url)}" alt=""></button><div class="fila-tipo">${nombre("dibujo", d)}${borrar("dibujo", d, usa ? "Está en uso: elegí otro antes de borrarlo" : "")}</div>${usa ? `<span class="en-uso">${ic("listo")}En uso</span>` : `<button class="boton" data-usar="${d.id}">Usar este</button>`}</div>`;
      }).join("")}<label class="dibujo-nuevo">${ic("mas")}Agregar un dibujo o una foto<span class="suave">PNG, JPG, WEBP o SVG</span><input type="file" data-dibujo accept=".png,.jpg,.jpeg,.webp,.svg"></label></div>
      ${estado.para_reponer ? `<button class="boton" data-reponer>${ic("volver")}Reponer los incluidos (${estado.para_reponer})</button>` : ""}`;
  }

  // --- Clics ---
  // Dónde aparece un recuadro nuevo: el primer lugar que no pise a otro.
  function lugarLibre() {
    for (const y of [50, 22, 78, 36, 64]) {
      for (const x of [50, 25, 75]) {
        if (!estado.partes.some((p) => p.recuadro && Math.abs(p.recuadro.x - x) < 24 && Math.abs(p.recuadro.y - y) < 11)) return { x, y };
      }
    }
    return { x: 50, y: 50 };
  }

  let arrastro = false;
  document.addEventListener("click", (ev) => {
    const b = ev.target.closest("#estructura button, #galeria button");
    if (!b) {
      if (arrastro) return;
      if (abierto && !ev.target.closest(".desplegable")) { abierto = false; pintar(); }
      else if (ev.target.matches(".lienzo")) { elegida = null; pintar(); }
      return;
    }
    const d = b.dataset;
    if ("desplegar" in d) {
      abierto = !abierto;
      enfocar = ".opciones input";
      pintar();
    } else if ("elegir" in d) {
      elegida = Number(d.elegir) || null;
      pintar();
    } else if (d.poner) {
      abierto = false;
      elegida = Number(d.poner);
      guardar("ubicar", { id: d.poner, ...lugarLibre() });
    } else if (d.sacar) guardar("sacar", { id: d.sacar });
    else if (d.mover) guardar("mover", { clase: d.clase, id: d.id, hacia: d.mover });
    else if (d.borrar) guardar("borrar", { clase: d.borrar, id: d.id });
    else if (d.quitarLogo) guardar("logo", { id: d.quitarLogo });
    else if ("galeria" in d) { galeria.innerHTML = dibujos(); galeria.showModal(); }
    else if ("cerrar" in d) galeria.close();
    else if (d.usar) { if (Number(d.usar) !== estado.en_uso) guardar("usar-dibujo", { id: d.usar }); }
    else if ("reponer" in d) guardar("reponer-dibujos");
  });

  raiz.addEventListener("submit", (ev) => {
    ev.preventDefault();
    const form = ev.target;
    const clase = form.dataset.agregar;
    const campo = form.elements.nombre;
    const datos = { clase, nombre: campo.value };
    if (clase === "tipo") datos.parte = elegida;
    if ("ubicar" in form.dataset) Object.assign(datos, lugarLibre());
    guardar("agregar", datos, (antes) => {
      campo.value = "";
      if (clase !== "parte") return;
      const nueva = estado.partes.find((p) => !antes.partes.some((x) => x.id === p.id));
      if (nueva) elegida = nueva.id;
      abierto = false;
    });
  });

  // --- Campos ---
  document.addEventListener("keydown", (ev) => {
    const t = ev.target;
    if (t.matches("input[data-clase]")) {
      if (ev.key === "Enter") t.blur();
      if (ev.key === "Escape") { ev.preventDefault(); t.value = t.defaultValue; t.blur(); }
    }
  });
  document.addEventListener("change", (ev) => {
    const t = ev.target;
    const d = t.dataset;
    if (t.matches("input[data-clase]")) {
      t.defaultValue = t.value;  // ya no es algo a medio escribir
      guardar("renombrar", { clase: d.clase, id: d.id, nombre: t.value });
    } else if (d.pasar) guardar("pasar", { id: d.pasar, parte: t.value });
    else if (d.logo && t.files[0]) guardar("logo", { id: d.logo, archivo: t.files[0] });
    else if ("dibujo" in d && t.files[0]) guardar("agregar-dibujo", { archivo: t.files[0] });
    else if (d.lineaDe) {
      const r = parte(Number(d.lineaDe)).recuadro;
      // El punto arranca cerca del recuadro, hacia el centro.
      const punto = t.checked ? { px: r.x, py: lim(r.y + (r.y > 60 ? -20 : 20)) } : {};
      guardar("ubicar", { id: d.lineaDe, x: r.x, y: r.y, ...punto });
    }
  });

  // --- Mover recuadros y puntos ---
  const pieza = (el) => {
    const b = el.closest?.("[data-recuadro], [data-punto]");
    return b && { b, esPunto: "punto" in b.dataset, p: parte(Number(b.dataset.recuadro || b.dataset.punto)) };
  };
  function llevar({ b, esPunto, p }, x, y) {
    const r = p.recuadro;
    if (esPunto) { r.px = lim(x); r.py = lim(y); } else { r.x = lim(x); r.y = lim(y); }
    b.style.left = `${esPunto ? r.px : r.x}%`;
    b.style.top = `${esPunto ? r.py : r.y}%`;
    const linea = raiz.querySelector(`[data-linea="${p.id}"]`);
    if (!linea) return;
    linea.setAttribute(esPunto ? "x1" : "x2", esPunto ? r.px : r.x);
    linea.setAttribute(esPunto ? "y1" : "y2", esPunto ? r.py : r.y);
  }
  const guardarLugar = (p) => guardar("ubicar", { id: p.id, ...p.recuadro });

  raiz.addEventListener("pointerdown", (ev) => {
    const q = pieza(ev.target);
    if (!q || ev.button) return;
    arrastro = false;
    const lienzo = raiz.querySelector(".lienzo").getBoundingClientRect();
    const caja = q.b.getBoundingClientRect();
    const dx = ev.clientX - caja.x - caja.width / 2;
    const dy = ev.clientY - caja.y - caja.height / 2;
    elegida = q.p.id;
    abierto = false;
    const seguir = (m) => {
      if (!arrastro && Math.hypot(m.clientX - ev.clientX, m.clientY - ev.clientY) < 4) return;
      arrastro = true;
      llevar(q, (m.clientX - dx - lienzo.x) / lienzo.width * 100, (m.clientY - dy - lienzo.y) / lienzo.height * 100);
    };
    const soltar = () => {
      removeEventListener("pointermove", seguir);
      removeEventListener("pointerup", soltar);
      removeEventListener("pointercancel", soltar);
      if (arrastro) guardarLugar(q.p);
      pintar();  // queda pendiente hasta después del clic
      setTimeout(() => { arrastro = false; });
    };
    addEventListener("pointermove", seguir);
    addEventListener("pointerup", soltar);
    addEventListener("pointercancel", soltar);
  });

  raiz.addEventListener("keydown", (ev) => {
    const paso = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[ev.key];
    const q = paso && pieza(ev.target);
    if (!q) return;
    ev.preventDefault();
    const r = q.p.recuadro;
    llevar(q, (q.esPunto ? r.px : r.x) + paso[0], (q.esPunto ? r.py : r.y) + paso[1]);
    guardarLugar(q.p);
  });
  // Con el teclado (Enter) también se elige.
  raiz.addEventListener("click", (ev) => {
    const q = pieza(ev.target);
    if (q && !ev.detail) { elegida = q.p.id; pintar(); }
  });

  pintar();
});
