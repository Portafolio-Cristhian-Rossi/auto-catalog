"use strict";

// Inventario: los filtros, la lista y la ficha del producto elegido. Cómo se guarda y se
// vuelve a dibujar está en pantalla.js.
document.addEventListener("DOMContentLoaded", () => {
  const raiz = document.getElementById("inventario");
  const buscador = document.getElementById("buscar");
  const zonas = Object.fromEntries(["filtros", "lista", "ficha"].map((z) => [z, document.getElementById(`zona-${z}`)]));
  const POR_TANDA = 100;

  let estado = JSON.parse(document.getElementById("estado").textContent);
  let elegida = "";          // clave de la ficha abierta
  let nuevo = null;          // el producto que se está cargando; no se pierde al mirar otro
  let cargando = false;      // se está viendo el nuevo, no el elegido
  let agregando = false;     // ya se mandó: un segundo clic no lo repite
  let marcaNueva = false;    // se está escribiendo el nombre de una marca que no está
  let porcentaje = null;     // lo escrito en "Cambiar precio" de varios, o null
  let masOpciones = false;
  let mostrar = false;       // llevar la lista hasta el elegido
  let tope = POR_TANDA;
  let escritas = {};         // la versión que se está por agregar
  const marcadas = new Set();
  const desplegadas = new Set();

  const direccion = new URLSearchParams(location.search);
  const filtro = Object.fromEntries(["ver", "marca", "parte", "tipo"].map((c) => [c, direccion.get(c) || ""]));
  buscador.value = direccion.get("q") || "";

  const { guardar, pintar, enfocar } = crearPantalla({
    direccion: raiz.dataset.accion,
    recibir(otro) { const antes = estado; estado = otro; return antes; },
    dibujar,
  });

  // --- Datos ---
  const fichaDe = (clave) => estado.fichas.find((f) => f.clave === clave);
  const parteDe = (tipo) => estado.partes.find((p) => p.tipos.some((t) => t.id === tipo));
  const tipoDe = (id) => parteDe(id)?.tipos.find((t) => t.id === id);
  const marcaDe = (id) => estado.marcas.find((m) => m.id === id);
  const plata = (precio) => Number(precio).toLocaleString("es-UY", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const simple = (texto) => texto.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();

  const caja = (fondo, borde, extra = "") => `<svg class="ilu" viewBox="0 0 32 32" aria-hidden="true"><path d="M4 11l12-6 12 6v12l-12 6-12-6z" fill="${fondo}"/><path d="M4 11l12 6 12-6M16 17v12" fill="none" stroke="${borde}" stroke-width="2" stroke-linejoin="round"/><path d="M10 8l12 6" stroke="${borde}" stroke-width="2"/>${extra}</svg>`;
  const VER = {
    "": ["Todos", (f) => !f.discontinuada, caja("#e9c48f", "#8a5a1f")],
    "sin-stock": ["Sin stock", (f) => f.versiones.some((v) => !v.en_stock && !v.discontinuada),
      caja("#f3c9c9", "#a33", '<circle cx="24" cy="23" r="7" fill="#c62828"/><path d="M21.5 20.5l5 5M26.5 20.5l-5 5" stroke="#fff" stroke-width="2" stroke-linecap="round"/>')],
    nuevos: ["Nuevos", (f) => f.nuevo,
      caja("#bfe6cd", "#1e7a45", '<path d="M23 14l2.3 4.9 5.2.7-3.8 3.7 1 5.3-4.7-2.6-4.7 2.6 1-5.3-3.8-3.7 5.2-.7z" fill="#f5b301" stroke="#fff"/>')],
    completar: ["Para completar", (f) => !f.discontinuada && (f.falta.length || f.revisar),
      '<svg class="ilu" viewBox="0 0 32 32" aria-hidden="true"><rect x="5" y="5" width="19" height="24" rx="3" fill="#fbe3b3"/><rect x="10" y="3" width="9" height="5" rx="1.5" fill="#a86b00"/><path d="M9 13h3M9 18h3M9 23h3" stroke="#a86b00" stroke-width="2.5"/><path d="M14 13h6M14 18h4" stroke="#c99a3c" stroke-width="2"/><path d="M17 27l1-4 9-9 3 3-9 9z" fill="#2b6f95" stroke="#fff"/></svg>'],
    discontinuados: ["Discontinuados", (f) => f.versiones.some((v) => v.discontinuada),
      caja("#d5dadd", "#7b858b", '<circle cx="24" cy="23" r="7" fill="#5d666b"/><path d="M20.5 23h7" stroke="#fff" stroke-width="2.5" stroke-linecap="round"/>')],
  };
  const logo = (m) => `<span class="logo-marca">${m.logo ? `<img src="${e(m.logo)}" alt="">` : `<i>${e(m.nombre[0])}</i>`}</span>`;

  // Lo que venga mal en la dirección no filtra.
  if (!VER[filtro.ver]) filtro.ver = "";
  if (!marcaDe(Number(filtro.marca))) filtro.marca = "";
  if (!estado.partes.some((p) => p.id === Number(filtro.parte))) filtro.parte = "";
  if (parteDe(Number(filtro.tipo))?.id !== Number(filtro.parte)) filtro.tipo = "";

  function filtradas() {
    const palabras = simple(buscador.value).split(/\s+/).filter(Boolean);
    return estado.fichas.filter((f) => {
      if (!VER[filtro.ver][1](f)) return false;
      if (filtro.marca && f.marca !== Number(filtro.marca)) return false;
      if (filtro.tipo ? f.tipo !== Number(filtro.tipo) : filtro.parte && parteDe(f.tipo).id !== Number(filtro.parte)) return false;
      if (!palabras.length) return true;
      const texto = simple([f.nombre, marcaDe(f.marca)?.nombre || "", tipoDe(f.tipo).nombre, f.vinetas,
        ...f.versiones.flatMap((v) => [v.codigo, v.version])].join(" "));
      return palabras.every((p) => texto.includes(p));
    });
  }

  function cambioElFiltro() {
    tope = POR_TANDA;
    marcadas.clear();
    porcentaje = null;
    const partes = new URLSearchParams(Object.entries({ q: buscador.value.trim(), ...filtro }).filter(([, v]) => v));
    history.replaceState(null, "", partes.size ? `?${partes}` : location.pathname);
    pintar();
  }

  const lista = crearDesplegables((id, valor) => {
    filtro[id] = valor;
    if (id === "parte") filtro.tipo = "";
    cambioElFiltro();
  });

  // --- Dibujar ---
  function dibujar() {
    for (const clave of marcadas) if (!fichaDe(clave)) marcadas.delete(clave);
    if (!fichaDe(elegida)) elegida = "";
    const f = cargando ? nuevo : fichaDe(elegida);
    zonas.filtros.innerHTML = filtros();
    zonas.lista.innerHTML = productos();
    zonas.ficha.innerHTML = f ? (cargando ? fichaNueva() : ficha(f)) : "";
    raiz.classList.toggle("con-ficha-abierta", Boolean(f));
    const total = document.getElementById("menu-sin-stock");
    total.textContent = estado.sin_stock;
    total.hidden = !estado.sin_stock;
    if (mostrar) zonas.lista.querySelector(".fila-producto.elegida")?.scrollIntoView({ block: "nearest" });
    mostrar = false;
  }

  function filtros() {
    const parte = estado.partes.find((p) => p.id === Number(filtro.parte));
    const opcion = (o) => ({ valor: String(o.id), texto: o.nombre });
    return `${lista("ver", "Estado", Object.entries(VER).map(([valor, [texto, entra, dibujo]]) =>
      ({ valor, texto, dibujo, cantidad: estado.fichas.filter(entra).length })), filtro.ver)}
      ${lista("marca", "Marca", [{ valor: "", texto: "Todas las marcas", dibujo: ic("marca") }, ...estado.marcas.map((m) => ({ ...opcion(m), dibujo: logo(m) }))], filtro.marca)}
      <div class="grupo-bici" role="group" aria-label="Parte de la bici">${ic("parte")}${lista("parte", "Parte de la bici", [{ valor: "", texto: "Toda la bici" }, ...estado.partes.map(opcion)], filtro.parte)}
      ${parte ? `<span class="flecha" aria-hidden="true">›</span>${ic("tipo")}${lista("tipo", "Tipo de pieza", [{ valor: "", texto: "Todos los tipos" }, ...parte.tipos.map(opcion)], filtro.tipo)}` : ""}</div>
      ${buscador.value.trim() || Object.values(filtro).some(Boolean) ? `<button class="icono" data-limpiar>${ic("cerrar")}Quitar filtros</button>` : ""}`;
  }

  function productos() {
    const todas = filtradas();
    if (!todas.length) {
      return estado.fichas.length
        ? '<p class="vacio">No hay productos con ese filtro.</p>'
        : '<p class="vacio">Todavía no hay productos. Empezá con “Agregar producto”.</p>';
    }
    if (mostrar) tope = Math.max(tope, todas.findIndex((f) => f.clave === elegida) + 1);
    return `${marcadas.size ? varios() : ""}
      <label class="elegir-todos suave"><input type="checkbox" data-todos data-clave="todos"${todas.every((f) => marcadas.has(f.clave)) ? " checked" : ""}>${todas.length === 1 ? "Elegir el único" : `Elegir los ${todas.length}`}</label>
      ${todas.slice(0, tope).map(fila).join("")}
      ${todas.length > tope ? `<p class="mas-productos"><button class="boton" data-mas>Mostrar más (quedan ${todas.length - tope})</button></p>` : ""}`;
  }

  function varios() {
    const n = marcadas.size;
    const vuelve = filtro.ver === "discontinuados";
    return `<div class="varios" role="group" aria-label="Cambiar los elegidos"><b>${n} elegido${n > 1 ? "s" : ""}</b>${porcentaje !== null
      ? `<form data-porcentaje><input name="valor" value="${e(porcentaje)}" inputmode="decimal" data-clave="porcentaje" aria-label="Porcentaje: 10 sube un 10 %, -5 baja un 5 %" title="10 sube un 10 %; -5 baja un 5 %"> % <button>Aplicar</button><button type="button" data-porcentaje-no>Cancelar</button></form>`
      : `<button data-varios="stock" data-valor="1">${ic("stock")}Hay stock</button><button data-varios="stock" data-valor="0">${ic("sin-stock")}Sin stock</button>
        <button data-porcentaje-si>${ic("precio")}Cambiar precio</button>
        <button data-varios="discontinuar" data-valor="${vuelve ? 0 : 1}">${ic(vuelve ? "poner" : "sacar")}${vuelve ? "Volver a vender" : "Discontinuar"}</button>
        <button data-soltar aria-label="Soltar todos" title="Soltar todos">${ic("cerrar")}</button>`}</div>`;
  }

  const stock = (v, nombre, [si, no] = ["Hay stock", "Sin stock"]) => (v.discontinuada
    ? '<span class="suave sin-venta">Discontinuado</span>'
    : `<button type="button" class="stock${v.en_stock ? "" : " no"}" data-stock="${v.id}" data-clave="stock-${v.id}" title="Tocá para cambiar" aria-label="${e(nombre)}: ${v.en_stock ? "hay stock" : "sin stock"}">${ic(v.en_stock ? "stock" : "sin-stock")}${v.en_stock ? si : no}</button>`);
  const precio = (v, nombre) =>
    `<label class="precio-fila"><span>US$</span><input inputmode="decimal" value="${v.precio === null ? "" : plata(v.precio)}" placeholder="Falta" aria-label="Precio de ${e(nombre)}" data-campo="precio" data-producto="${v.id}" data-clave="fila-precio-${v.id}"></label>`;

  function fila(f) {
    const [v] = f.versiones;
    const precios = f.versiones.filter((x) => x.precio !== null).map((x) => Number(x.precio));
    const [menor, mayor] = [Math.min(...precios), Math.max(...precios)];
    const abierta = desplegadas.has(f.clave);
    const conStock = f.versiones.filter((x) => x.en_stock && !x.discontinuada).length;
    const aviso = f.revisar ? f.nota || "Para revisar" : f.falta.length ? `Falta ${f.falta.join(" y ")}` : "";
    return `<div class="fila-producto${f.clave === elegida && !cargando ? " elegida" : ""}${f.discontinuada ? " fuera" : ""}" data-abrir="${f.clave}">
      <input type="checkbox" data-marcar="${f.clave}" data-clave="marcar-${f.clave}" aria-label="Elegir ${e(f.nombre)}"${marcadas.has(f.clave) ? " checked" : ""}>
      ${f.fotos.length ? `<img class="foto" src="${e(f.fotos[0].url)}" alt="" loading="lazy">` : '<span class="foto vacia">Sin foto</span>'}
      <div><button class="nombre" data-clave="abrir-${f.clave}">${e(f.nombre)}</button>${f.nuevo ? ` <span class="nuevo">${ic("nuevo")}Nuevo</span>` : ""}
        <p class="suave datos">${[["codigo", f.con_versiones ? "" : v.codigo], ["tipo", tipoDe(f.tipo).nombre], ["marca", marcaDe(f.marca)?.nombre]].filter(([, x]) => x).map(([n, x]) => `<span>${ic(n)}${e(x)}</span>`).join(" ")}</p>
        ${aviso && !f.discontinuada ? `<p class="ojo">${ic("completar")}${e(aviso)}</p>` : ""}</div>
      ${f.con_versiones
        ? `<span class="rango">${precios.length ? plata(menor) + (menor === mayor ? "" : ` a ${plata(mayor)}`) : "Falta"}</span>
          <button class="chip" data-desplegar="${f.clave}" data-clave="desplegar-${f.clave}" aria-expanded="${abierta}" title="${conStock} de ${f.versiones.length} con stock">${ic("version")}${f.versiones.length} ${f.versiones.length === 1 ? "versión" : "versiones"}${ic(abierta ? "arriba" : "abajo")}</button>`
        : precio(v, f.nombre) + stock(v, f.nombre)}</div>
      ${f.con_versiones && abierta ? f.versiones.map((x) => `<div class="fila-version"><span>${e(x.version || "Sin nombre")} <span class="suave">${e(x.codigo)}</span></span>${precio(x, `${f.nombre} ${x.version}`)}${stock(x, `${f.nombre} ${x.version}`)}</div>`).join("") : ""}`;
  }

  // --- La ficha ---
  const opciones = (items, valor) => items.map(([v, t]) => `<option value="${e(v)}"${String(v) === String(valor ?? "") ? " selected" : ""}>${e(t)}</option>`).join("");
  const tipos = (valor) => estado.partes.map((p) => `<optgroup label="${e(p.nombre)}">${opciones(p.tipos.map((t) => [t.id, t.nombre]), valor)}</optgroup>`).join("");
  const marcas = (valor) => opciones([["", "Sin marca"], ...estado.marcas.map((m) => [m.id, m.nombre]), ["nueva", "Otra marca…"]], marcaNueva ? "nueva" : valor);
  const titulo = (texto) => `<header><h2>${texto}</h2><button type="button" class="icono" data-cerrar aria-label="Cerrar" title="Cerrar">${ic("cerrar")}</button></header>`;

  function fotos(todas) {
    const sobran = todas.length > estado.maximo_fotos;
    return `<div class="fotos">${todas.map((f, i) => `<div class="una-foto" draggable="true" data-foto="${f.id}"><img src="${e(f.url)}" alt="Foto ${i + 1}">${i
      ? `<button type="button" class="principal" data-principal="${f.id}" aria-label="Poner la foto ${i + 1} como principal" title="Poner como principal">${ic("principal")}</button>` : "<small>Principal</small>"}
      <button type="button" data-quitar-foto="${f.id}" aria-label="Quitar la foto ${i + 1}" title="Quitar">${ic("borrar")}</button></div>`).join("")}
      <label class="foto-nueva" title="Agregar fotos">${ic("imagen")}Agregar<input type="file" data-subir multiple accept=".png,.jpg,.jpeg,.webp" aria-label="Agregar fotos"></label></div>
      ${todas.length > 1 ? `<p class="suave chico">Arrastralas para cambiar el orden.${sobran ? ` En el catálogo salen las primeras ${estado.maximo_fotos}.` : ""}</p>` : ""}`;
  }

  const campo = (icono, rotulo, control, aclaracion = "") => `<label class="campo-ficha"><b>${ic(icono)}${rotulo}${aclaracion ? ` <span class="suave">${aclaracion}</span>` : ""}</b>${control}</label>`;
  // Cada ficha tiene sus claves: lo que se escribe en una no aparece en otra.
  const suya = () => (cargando ? "nuevo" : elegida);
  const entrada = (nombre, valor, extra = "") => `<input class="campo" data-campo="${nombre}" data-clave="${suya()}-${nombre}" value="${e(valor)}" ${extra}>`;
  const tipoYMarca = (f, vacio) => `<div class="par">${campo("tipo", "Tipo de pieza", `<select class="campo" data-campo="tipo" data-clave="${suya()}-tipo">${vacio}${tipos(f.tipo)}</select>`)}
    ${campo("marca", "Marca", `<select class="campo" data-campo="marca" data-clave="${suya()}-marca">${marcas(f.marca)}</select>`)}</div>
    ${marcaNueva ? campo("marca", "Nombre de la marca", entrada("marca_nueva", f.marca_nueva || "", 'maxlength="60"')) : ""}`;
  const vinetas = (f) => campo("caracteristicas", "Características", `<textarea class="campo" rows="4" data-campo="vinetas" data-clave="${suya()}-vinetas">${e(f.vinetas)}</textarea>`, "(una por línea)");

  function fichaNueva() {
    return `<form class="ficha-producto" data-nuevo>${titulo("Producto nuevo")}${fotos(nuevo.fotos)}
      ${campo("nombre", "Nombre", entrada("nombre", nuevo.nombre, 'maxlength="150" required'))}
      ${tipoYMarca(nuevo, '<option value="">Elegí uno</option>')}
      <div class="par">${campo("codigo", "Código", entrada("codigo", nuevo.codigo, 'maxlength="30" required'))}${campo("precio", "Precio", entrada("precio", nuevo.precio, 'inputmode="decimal"'), "(US$ con IVA)")}</div>
      <p class="campo-ficha"><b>${ic("stock")}Stock</b><button type="button" class="stock${nuevo.en_stock ? "" : " no"}" data-stock-nuevo data-clave="stock-nuevo">${ic(nuevo.en_stock ? "stock" : "sin-stock")}${nuevo.en_stock ? "Hay stock" : "Sin stock"}</button></p>
      ${vinetas(nuevo)}
      <section class="pie"><button class="boton principal">${ic("mas")}Agregar producto</button><button type="button" class="boton" data-cancelar>${ic("cerrar")}Cancelar</button></section>
      <section><h2>${ic("version")}Versiones</h2><p class="suave chico">¿Viene en varias medidas o colores? El código, el precio y el stock de arriba quedan para la primera versión.</p>
        <button class="boton" data-y-versiones>${ic("mas")}Agregar producto y sus versiones</button></section></form>`;
  }

  function ficha(f) {
    const [v] = f.versiones;
    return `<aside class="ficha-producto" aria-label="${e(f.nombre)}">${titulo("Editar producto")}${fotos(f.fotos)}
      ${f.revisar ? `<p class="ojo">${ic("completar")}${e(f.nota || "Marcado para revisar.")}</p><button class="boton" data-revisado>${ic("listo")}Ya lo revisé</button>` : ""}
      ${campo("nombre", "Nombre", entrada("nombre", f.nombre, 'maxlength="150"'))}
      ${tipoYMarca(f, "")}
      ${f.con_versiones ? versiones(f) : `<div class="par">${campo("codigo", "Código", entrada("codigo", v.codigo, `maxlength="30" data-producto="${v.id}"`))}
        ${campo("precio", "Precio", entrada("precio", v.precio === null ? "" : plata(v.precio), `inputmode="decimal" placeholder="Falta" data-producto="${v.id}"`), "(US$ con IVA)")}</div>
        <div class="campo-ficha"><b>${ic("stock")}Stock</b>${stock(v, f.nombre)}</div>
        <section><h2>${ic("version")}Versiones</h2><p class="suave chico">¿Viene en varias medidas o colores? Cada versión lleva su código, su precio y su stock.</p>
          <button class="boton" data-con-versiones>${ic("mas")}Agregar versiones</button></section>`}
      ${vinetas(f)}
      <section><details data-mas-opciones${masOpciones ? " open" : ""}><summary>${ic("opciones")}Más opciones</summary>${opcionesDe(f)}</details></section>
      <section class="pie"><button class="boton" data-discontinuar="${f.discontinuada ? 0 : 1}">${ic(f.discontinuada ? "poner" : "sacar")}${f.discontinuada ? "Volver a vender" : "Discontinuar"}</button>
        <button class="icono borra" data-eliminar>${ic("borrar")}Eliminar</button></section></aside>`;
  }

  function versiones(f) {
    const sola = f.versiones.length === 1;
    const de = (v, nombre, valor, rotulo, extra = "") => `<input class="campo" data-campo="${nombre}" data-producto="${v.id}" data-clave="version-${nombre}-${v.id}" value="${e(valor)}" aria-label="${rotulo}" ${extra}>`;
    return `<section><h2>${ic("version")}Versiones</h2><p class="suave chico">En el catálogo salen en un solo recuadro.</p>
      ${f.versiones.map((v) => `<div class="una-version${v.discontinuada ? " fuera" : ""}">${de(v, "version", v.version, "Versión", 'maxlength="80" placeholder="Qué versión es (medida, color…)"')}
        ${de(v, "codigo", v.codigo, "Código", 'maxlength="30"')}${de(v, "precio", v.precio === null ? "" : plata(v.precio), "Precio en US$", 'inputmode="decimal" placeholder="US$"')}
        ${stock(v, `${f.nombre} ${v.version}`, ["Hay", "No hay"])}
        <span><button class="icono" data-vender="${v.id}" data-valor="${v.discontinuada ? 0 : 1}" aria-label="${v.discontinuada ? "Volver a vender" : "Discontinuar"} ${e(v.version)}" title="${v.discontinuada ? "Volver a vender" : "Discontinuar"}">${ic(v.discontinuada ? "poner" : "sacar")}</button><button class="icono borra" data-quitar-version="${v.id}" aria-label="Eliminar ${e(v.version)}" title="Eliminar versión"${sola ? " disabled" : ""}>${ic("borrar")}</button></span></div>`).join("")}
      <form class="version-nueva" data-version-nueva><p><b>Agregar otra versión</b></p><input class="campo" name="version" required maxlength="80" placeholder="Ej.: 29 pulgadas" aria-label="Versión nueva" data-clave="nueva-version" value="${e(escritas.version || "")}">
        <input class="campo" name="codigo" required maxlength="30" placeholder="Código" aria-label="Código de la versión nueva" data-clave="nueva-codigo" value="${e(escritas.codigo || "")}"><input class="campo" name="precio" inputmode="decimal" placeholder="US$" aria-label="Precio de la versión nueva" data-clave="nueva-precio" value="${e(escritas.precio || "")}"><button class="boton">${ic("mas")}Agregar</button></form>
      ${sola ? `<button class="icono" data-sin-versiones>${ic("producto")}Dejarlo sin versiones</button>` : ""}</section>`;
  }

  function opcionesDe(f) {
    const medidas = tipoDe(f.tipo).medidas;
    return `<div class="par">${campo("fecha", "Fecha de alta", entrada("alta", f.alta, 'type="date"'))}
      ${campo("recuadro", "Recuadro", `<select class="campo" data-campo="tamano" data-clave="${suya()}-tamano">${opciones([["auto", "Automático"], ["normal", "Normal"], ["ancha", "Ancho"]], f.tamano)}</select>`, "(tamaño)")}</div>
      <p class="suave chico">Lleva el sello de nuevo los primeros 30 días desde la fecha de alta.</p>
      ${medidas.length ? `<h3>${ic("medidas")}Medidas</h3>${f.versiones.map((v) => `${f.con_versiones ? `<p class="suave">${e(v.version || v.codigo)}</p>` : ""}<div class="medidas">${medidas.map((m) =>
        `<label>${e(m.nombre)}<input class="campo" maxlength="60" data-medida="${m.id}" data-producto="${v.id}" data-clave="medida-${m.id}-${v.id}" value="${e(v.medidas[m.id] || "")}"></label>`).join("")}</div>`).join("")}` : ""}
      ${campo("completar", "Nota para revisar", entrada("nota", f.revisar ? f.nota : "", 'placeholder="Ej.: confirmar el precio"'), "(no sale en el catálogo)")}`;
  }

  // --- Cargar uno nuevo ---
  function cargar() {
    nuevo ||= { nombre: "", tipo: filtro.tipo, marca: filtro.marca, marca_nueva: "", codigo: "", precio: "", vinetas: "", en_stock: true, fotos: [] };
    cargando = true;
    marcaNueva = Boolean(nuevo.marca_nueva);
    enfocar("[data-nuevo] [data-campo=nombre]");
    pintar();
  }

  function agregar(conVersiones) {
    if (agregando) return;
    agregando = true;
    const { fotos: suyas, en_stock, marca_nueva, ...datos } = nuevo;
    guardar("agregar", {
      ...datos, en_stock: en_stock ? 1 : 0, marca_nueva: marcaNueva ? marca_nueva : "", fotos: suyas.map((f) => f.archivo),
    }, (antes, r) => {
      suyas.forEach((f) => URL.revokeObjectURL(f.url));
      nuevo = null;
      cargando = marcaNueva = false;
      abrir(r.ficha);
      // Que se vea en la lista, aunque hubiera otro filtro puesto.
      if (!filtradas().some((f) => f.clave === r.ficha)) limpiar();
      if (conVersiones) darVersiones();
    }).finally(() => { agregando = false; });
  }

  function darVersiones() {
    guardar("con-versiones", { ficha: elegida }, (antes, r) => { abrir(r.ficha); enfocar(".una-version input"); });
  }

  function limpiar() {
    buscador.value = "";
    for (const c of Object.keys(filtro)) filtro[c] = "";
    cambioElFiltro();
  }

  function abrir(clave) {
    elegida = clave;
    cargando = marcaNueva = false;
    escritas = {};
    zonas.ficha.scrollTop = 0;
    mostrar = true;
  }

  function moverFoto(id, lugar) {
    if (!cargando) { guardar("mover-foto", { ficha: elegida, foto: id, lugar }); return; }
    const i = nuevo.fotos.findIndex((f) => f.id === id);
    nuevo.fotos.splice(lugar, 0, ...nuevo.fotos.splice(i, 1));
    pintar();
  }

  // --- Clics ---
  document.addEventListener("click", (ev) => {
    const b = ev.target.closest("main button");
    if (!b) {
      const f = ev.target.closest("[data-abrir]");
      if (f && !ev.target.closest("input, label")) { abrir(f.dataset.abrir); pintar(); }
      return;
    }
    const d = b.dataset;
    const todas = () => ({ fichas: [...marcadas] });
    if ("agregarProducto" in d) cargar();
    else if ("limpiar" in d) limpiar();
    else if ("mas" in d) { tope += POR_TANDA; pintar(); }
    else if (b.matches(".fila-producto .nombre")) { abrir(b.closest("[data-abrir]").dataset.abrir); pintar(); }
    else if (d.desplegar) {
      if (!desplegadas.delete(d.desplegar)) desplegadas.add(d.desplegar);
      pintar();
    } else if (d.stock) guardar("stock", { producto: d.stock, valor: b.matches(".no") ? 1 : 0 });
    // Varios a la vez
    else if (d.varios) guardar(d.varios, { ...todas(), valor: d.valor }, () => marcadas.clear());
    else if ("soltar" in d) { marcadas.clear(); pintar(); }
    else if ("porcentajeSi" in d) { porcentaje = ""; enfocar("[data-porcentaje] input"); pintar(); }
    else if ("porcentajeNo" in d) { porcentaje = null; pintar(); }
    // La ficha
    else if ("cerrar" in d) { cargando = marcaNueva = false; elegida = ""; pintar(); }
    else if ("cancelar" in d) { nuevo = null; cargando = marcaNueva = false; pintar(); }
    else if ("stockNuevo" in d) { nuevo.en_stock = !nuevo.en_stock; pintar(); }
    else if (d.principal) moverFoto(d.principal, 0);
    else if (d.quitarFoto) {
      if (!cargando) { guardar("quitar-foto", { ficha: elegida, foto: d.quitarFoto }); return; }
      nuevo.fotos = nuevo.fotos.filter((f) => f.id !== d.quitarFoto);
      pintar();
    } else if ("revisado" in d) guardar("cambiar", { ficha: elegida, campo: "nota", valor: "" });
    else if (d.discontinuar) guardar("discontinuar", { fichas: elegida, valor: d.discontinuar });
    else if ("eliminar" in d) guardar("eliminar", { ficha: elegida });
    else if ("conVersiones" in d) darVersiones();
    else if ("sinVersiones" in d) guardar("sin-versiones", { ficha: elegida }, (antes, r) => abrir(r.ficha));
    else if (d.quitarVersion) guardar("quitar-version", { producto: d.quitarVersion });
    else if (d.vender) guardar("discontinuar", { producto: d.vender, valor: d.valor });
  });

  document.addEventListener("submit", (ev) => {
    const form = ev.target;
    if (!form.closest("#inventario")) return;
    ev.preventDefault();
    if ("nuevo" in form.dataset) agregar("yVersiones" in (ev.submitter?.dataset || {}));
    else if ("porcentaje" in form.dataset) {
      guardar("porcentaje", { fichas: [...marcadas], valor: form.elements.valor.value }, () => { porcentaje = null; marcadas.clear(); });
    } else if ("versionNueva" in form.dataset) {
      const campos = ["version", "codigo", "precio"].map((c) => form.elements[c]);
      guardar("agregar-version", { ficha: elegida, ...Object.fromEntries(campos.map((c) => [c.name, c.value])) }, () => {
        escritas = {};
        enfocar("[data-version-nueva] input");
      });
    }
  });

  // --- Campos ---
  // Lo que se va escribiendo en lo que todavía no se guardó.
  buscador.addEventListener("input", cambioElFiltro);
  raiz.addEventListener("input", (ev) => {
    const t = ev.target;
    if (t.closest("[data-porcentaje]")) porcentaje = t.value;
    else if (t.closest("[data-nuevo]") && t.dataset.campo && t.value !== "nueva") nuevo[t.dataset.campo] = t.value;
    else if (t.closest("[data-version-nueva]")) escritas[t.name] = t.value;
  });

  raiz.addEventListener("keydown", (ev) => {
    const t = ev.target;
    if (!t.matches("input[data-campo], input[data-medida]") || t.closest("[data-nuevo]")) return;
    if (ev.key === "Enter") { ev.preventDefault(); t.blur(); }
    if (ev.key === "Escape") { ev.preventDefault(); t.value = t.defaultValue; t.blur(); }
  });

  raiz.addEventListener("change", (ev) => {
    const t = ev.target;
    const d = t.dataset;
    if (d.marcar) {
      if (t.checked) marcadas.add(d.marcar); else marcadas.delete(d.marcar);
      pintar();
    } else if ("todos" in d) {
      filtradas().forEach((f) => (t.checked ? marcadas.add(f.clave) : marcadas.delete(f.clave)));
      pintar();
    } else if ("subir" in d) {
      if (!cargando) { guardar("agregar-fotos", { ficha: elegida, fotos: [...t.files] }); return; }
      nuevo.fotos.push(...[...t.files].map((archivo) => {
        const url = URL.createObjectURL(archivo);
        return { id: url, url, archivo };
      }));
      pintar();
    } else if (d.campo === "marca") {
      marcaNueva = t.value === "nueva";
      if (marcaNueva) enfocar("[data-campo=marca_nueva]");
      if (marcaNueva || cargando) pintar();
      else guardar("cambiar", { ficha: elegida, campo: "marca", valor: t.value });
    } else if (cargando && t.closest("[data-nuevo]")) {
      return;  // se guarda todo junto
    } else if (d.medida || d.campo) {
      t.defaultValue = t.value;  // ya no es algo a medio escribir
      if (d.medida) guardar("medida", { producto: d.producto, medida: d.medida, valor: t.value });
      else if (d.producto) guardar("cambiar", { producto: d.producto, campo: d.campo, valor: t.value });
      else guardar("cambiar", { ficha: elegida, campo: d.campo, valor: t.value }, () => { if (d.campo === "marca_nueva") marcaNueva = false; });
    }
  });

  raiz.addEventListener("toggle", (ev) => {
    if (ev.target.matches("[data-mas-opciones]")) masOpciones = ev.target.open;
  }, true);

  // --- Arrastrar fotos para ordenarlas ---
  let arrastrada = "";
  raiz.addEventListener("dragstart", (ev) => {
    arrastrada = ev.target.closest?.("[data-foto]")?.dataset.foto || "";
    if (arrastrada) ev.dataTransfer.effectAllowed = "move";
  });
  raiz.addEventListener("dragover", (ev) => {
    if (arrastrada && ev.target.closest("[data-foto]")) ev.preventDefault();
  });
  raiz.addEventListener("drop", (ev) => {
    const destino = ev.target.closest("[data-foto]");
    if (!arrastrada || !destino) return;
    ev.preventDefault();
    const lugar = [...zonas.ficha.querySelectorAll("[data-foto]")].indexOf(destino);
    if (destino.dataset.foto !== arrastrada) moverFoto(arrastrada, lugar);
  });
  raiz.addEventListener("dragend", () => { arrastrada = ""; });

  if (direccion.has("nuevo")) {
    history.replaceState(null, "", location.pathname);
    cargar();
  } else pintar();
});
