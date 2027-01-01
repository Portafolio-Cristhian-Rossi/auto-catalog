"use strict";

// Catálogos: la lista (#), el detalle de uno (#ver-12) y el armado de uno nuevo (#nuevo, o
// #nuevo-12 para arrancar con lo de otro). Cómo se guarda está en pantalla.js.
document.addEventListener("DOMContentLoaded", () => {
  const $ = (s) => document.querySelector(s);
  const raiz = $("#catalogos");
  const armando = $("#armando");
  const MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"];
  const TIPOS = {
    completo: ["Todos los productos", "producto"],
    novedades: ["Novedades", "nuevo"],
    seleccion: ["Una parte del inventario", "parte"],
  };
  const DISTRIBUCION = { izquierda: "Foto a la izquierda", derecha: "Foto a la derecha", arriba: "Foto arriba" };
  const BORDE = { sin: "sin borde", fino: "borde gris", color: "borde de color" };
  const ESQUINAS = { rectas: "esquinas rectas", suaves: "esquinas suaves", redondas: "esquinas redondas" };
  const SIN_FILTROS = { buscar: "", cuando: "", desde: "", hasta: "", tipo: "", diseno: "", estado: "" };

  let estado = JSON.parse($("#estado").textContent);
  let vista = "lista";
  let cual = null;       // el catálogo del detalle
  let pagina = 1;
  let filtros = { ...SIN_FILTROS };
  let recien = null;     // el que se acaba de generar
  let detalle = null;    // { id, productos, cambios } del que se está viendo
  let g = null;          // lo que se está armando
  let previa = null;     // lo último que respondió el programa sobre g
  const abiertos = new Set();  // los desplegables abiertos del armado

  const hoja = document.createElement("div");
  hoja.className = "hoja entera";
  const sombra = hoja.attachShadow({ mode: "open" });
  new ResizeObserver(() => medirHoja(hoja)).observe(hoja);

  const { guardar, pintar } = crearPantalla({
    direccion: raiz.dataset.accion,
    recibir(nuevo) { const antes = estado; estado = nuevo; return antes; },
    dibujar() {
      const altos = [...raiz.querySelectorAll(".se-desliza")].map((x) => x.scrollTop);
      raiz.innerHTML = { lista: verLista, detalle: verDetalle, nuevo: verNuevo }[vista]();
      raiz.querySelectorAll(".se-desliza").forEach((x, i) => { x.scrollTop = altos[i] || 0; });
      if ($("#lugar-hoja")) { $("#lugar-hoja").replaceWith(hoja); medirHoja(hoja); }
    },
  });

  // --- Piezas ---
  const buscar = (id) => estado.catalogos.find((c) => c.id === Number(id));
  const fecha = (f) => { const [a, m, d] = f.slice(0, 10).split("-"); return `${Number(d)}/${Number(m)}/${a}`; };
  const cuantos = (n, uno) => `${n} ${n === 1 ? uno : `${uno}s`}`;
  const direccionDe = (c, n) => `${raiz.dataset.direccion}${c.id}/pagina/${n}/?v=${c.version}`;
  const nombreDiseno = (d) => COMBINACIONES.find(([, ...c]) =>
    c.join() === [d.color_principal, d.color_precio, d.color_fondo].join().toLowerCase())?.[0] || "Colores propios";
  const muestra = (d) => `<i class="muestra">${[d.color_principal, d.color_precio, d.color_fondo].map((c) => `<span style="background:${e(c)}"></span>`).join("")}</i>`;
  const situacion = (c) => (c.viejo ? `<span class="situacion ${c.grave ? "mal" : "ojo"}">${ic("actualizar")}Quedó viejo</span>`
    : `<span class="situacion bien">${ic("listo")}Al día</span>`);
  const abrirPdf = (c) => (c.pdf ? `<a class="boton" href="${e(c.pdf)}" target="_blank">${ic("abrir")}Abrir PDF</a>` : "");
  const aLaLista = () => `<a class="icono" href="#">${ic("volver")}Catálogos</a>`;
  const letraDe = (valor) => estado.letras.find((l) => l.valor === valor) || estado.letras[0];
  const pasar = (total) => `<div class="pasar"><button class="boton" data-pasar="-1" data-clave="pasar-atras" aria-label="Página anterior"${pagina > 1 ? "" : " disabled"}>${ic("volver")}</button>
    <span>Página <b>${pagina}</b> de ${total}</span><button class="boton siguiente" data-pasar="1" data-clave="pasar-adelante" aria-label="Página siguiente"${pagina < total ? "" : " disabled"}>${ic("volver")}</button></div>`;

  const lista = crearDesplegables((id, valor) => {
    if (id === "base") usarDiseno(valor);
    else if (id === "marca") cambiar(() => { g.opciones.marca = Number(valor) || null; g.opciones.sacados = []; });
    else { filtros[id] = valor; pintar(); }
  });

  // --- La lista ---
  function filtrados() {
    const dia = (n) => { const d = new Date(`${estado.hoy}T12:00`); d.setDate(d.getDate() - n); return [d.getFullYear(), d.getMonth() + 1, d.getDate()].map((x) => String(x).padStart(2, "0")).join("-"); };
    let { desde, hasta } = filtros;
    if (filtros.cuando !== "fechas") {
      desde = filtros.cuando.startsWith("dias-") ? dia(Number(filtros.cuando.slice(5))) : "";
      hasta = "";
    }
    const llano = (t) => t.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
    return estado.catalogos.filter((c) => {
      const f = c.fecha.slice(0, 10);
      return llano(c.nombre).includes(llano(filtros.buscar.trim()))
        && (!desde || f >= desde) && (!hasta || f <= hasta)
        && (!filtros.cuando.startsWith("anio-") || f.startsWith(filtros.cuando.slice(5)))
        && (!filtros.tipo || c.tipo === filtros.tipo)
        && (!filtros.diseno || (c.diseno ? nombreDiseno(c.diseno) : "-") === filtros.diseno)
        && (!filtros.estado || (filtros.estado === "viejo") === Boolean(c.viejo));
    });
  }

  function barra() {
    const anios = [...new Set(estado.catalogos.map((c) => c.fecha.slice(0, 4)))];
    const fechas = [["", "Cualquier fecha"], ["dias-30", "Últimos 30 días"], ["dias-90", "Últimos 3 meses"],
      ...anios.map((a) => [`anio-${a}`, `Año ${a}`]), ["fechas", "Entre dos fechas…"]];
    const disenos = new Map(estado.catalogos.filter((c) => c.diseno).map((c) => [nombreDiseno(c.diseno), c.diseno]));
    const hay = Object.values(filtros).some(Boolean);
    return `<label class="buscador">${ic("buscar")}<input data-filtro="buscar" data-clave="buscar" value="${e(filtros.buscar)}" placeholder="Buscar por título" aria-label="Buscar por título"></label>
      <div class="filtros">${lista("cuando", "Fecha", fechas.map(([valor, texto]) => ({ valor, texto, dibujo: ic("fecha") })), filtros.cuando)}
      ${filtros.cuando === "fechas" ? `<span class="entre-fechas"><input type="date" class="campo" data-filtro="desde" data-clave="desde" value="${filtros.desde}" aria-label="Desde"> a <input type="date" class="campo" data-filtro="hasta" data-clave="hasta" value="${filtros.hasta}" aria-label="Hasta"></span>` : ""}
      ${lista("tipo", "Qué lleva", [{ valor: "", texto: "Lleven lo que lleven", dibujo: ic("catalogo") },
        ...Object.entries(TIPOS).map(([valor, [texto, icono]]) => ({ valor, texto, dibujo: ic(icono), cantidad: estado.catalogos.filter((c) => c.tipo === valor).length }))], filtros.tipo)}
      ${lista("diseno", "Diseño", [{ valor: "", texto: "Cualquier diseño", dibujo: ic("diseno") },
        ...[...disenos].map(([n, d]) => ({ valor: n, texto: n, dibujo: muestra(d) })),
        ...(estado.catalogos.some((c) => !c.diseno) ? [{ valor: "-", texto: "Sin diseño guardado", dibujo: ic("cerrar") }] : [])], filtros.diseno)}
      ${lista("estado", "Estado", [{ valor: "", texto: "Al día y viejos", dibujo: ic("opciones") }, { valor: "dia", texto: "Al día", dibujo: ic("listo") },
        { valor: "viejo", texto: "Quedaron viejos", dibujo: ic("actualizar") }], filtros.estado)}
      ${hay ? `<button class="icono" data-limpiar>${ic("cerrar")}Sacar filtros</button>` : ""}</div>`;
  }

  const tarjeta = (c) => `<article class="tarjeta${c.id === recien ? " recien" : ""}"><div class="tapa">
      <a class="ver-tapa" href="#ver-${c.id}" aria-label="Ver ${e(c.nombre)}">${c.pdf ? `<img src="${e(direccionDe(c, 0))}" alt="" loading="lazy">` : `<span class="suave">No se encuentra el PDF</span>`}</a>
      <div class="encima"><b>Nuevo a partir de este</b>
        <button class="boton principal" data-igual="${c.id}" data-clave="igual-${c.id}">${ic("actualizar")}Con productos de hoy</button>
        <a class="boton" href="#nuevo-${c.id}">${ic("editar")}Tocarlo antes</a>${abrirPdf(c)}</div></div>
    <a class="nombre-catalogo" href="#ver-${c.id}">${e(c.nombre)}</a>
    <p class="suave">${fecha(c.fecha)} · ${cuantos(c.productos, "producto")}</p>
    <p class="pie-tarjeta">${c.diseno ? `<span class="suave">${muestra(c.diseno)}${nombreDiseno(c.diseno)}</span>` : ""}${situacion(c)}</p></article>`;

  function verLista() {
    const cabecera = `<header class="cabecera"><h1>Catálogos</h1><a class="boton principal" href="#nuevo">${ic("mas")}Nuevo catálogo</a></header>`;
    if (!estado.catalogos.length) return `${cabecera}<p class="vacio">Todavía no generaste ningún catálogo.</p>`;
    const meses = new Map();
    for (const c of filtrados()) {
      const mes = `${MESES[Number(c.fecha.slice(5, 7)) - 1]} ${c.fecha.slice(0, 4)}`;
      meses.set(mes, [...(meses.get(mes) || []), c]);
    }
    return cabecera + barra() + ([...meses].map(([mes, cs]) =>
      `<h2 class="mes">${mes[0].toUpperCase()}${mes.slice(1)}</h2><div class="tarjetas">${cs.map(tarjeta).join("")}</div>`).join("")
      || `<p class="vacio">No hay catálogos con esos filtros.</p>`);
  }

  // --- El detalle ---
  const dato = (icono, nombre, valor) => `<div class="dato">${ic(icono)}<span class="suave">${nombre}</span><b>${valor}</b></div>`;

  async function pedirDetalle(id) {
    detalle = null;
    try {
      const r = await fetch(`${raiz.dataset.direccion}${id}/detalle/`);
      if (!r.ok) throw new Error(r.status);
      const datos = await r.json();
      if (vista !== "detalle" || cual !== id) return;
      detalle = { id, ...datos };
      pintar();
    } catch { avisar("No se pudo leer lo que lleva este catálogo."); }
  }

  function precios(o) {
    if (o.precios === "sin") return "Sin precios";
    return o.precios === "ajuste" && o.ajuste ? `Con ${o.ajuste > 0 ? "+" : ""}${o.ajuste}%` : "Los del inventario";
  }

  function verDetalle() {
    const c = buscar(cual);
    const o = c.opciones;
    const d = c.diseno;
    const nombres = (todos, ids) => todos.filter((x) => ids.includes(x.id)).map((x) => e(x.nombre)).join(", ") || "—";
    const portada = estado.imagenes.find((i) => i.id === c.portada);
    const cambios = detalle?.cambios || [];
    return `<header class="cabecera">${aLaLista()}<h1>${e(c.nombre)}</h1>${abrirPdf(c)}<button class="icono" data-borrar="${c.id}">${ic("borrar")}Borrar</button></header>
      <div class="diseno"><div class="mesa">${c.pdf ? `${pasar(c.paginas)}<div class="hoja entera"><img class="de-pdf" src="${e(direccionDe(c, pagina))}" alt="Página ${pagina}"></div>` : `<p class="vacio">No se encuentra el PDF.</p>`}</div>
      <aside class="opciones-diseno se-desliza" aria-label="Detalle">
        <p>${situacion(c)}</p><p class="suave chico">Generado el ${fecha(c.fecha)} a las ${c.fecha.slice(11)}.</p>
        ${c.viejo ? `<p class="chico ${c.grave ? "mal" : "ojo"}">${e(c.viejo)}.</p>
          <details data-abre="cambios"${abiertos.has("cambios") ? " open" : ""}><summary data-clave="cambios">Ver qué cambió</summary><ul class="productos-lista se-desliza">${cambios.map((x) => `<li><span>${e(x.nombre)}<br><span class="suave">${e(x.codigo)}</span></span><span class="${x.grave ? "mal" : "suave"}">${e(x.motivo)}</span></li>`).join("")}</ul></details>` : ""}
        <section><h2>${ic("copiar")}Nuevo a partir de este</h2><div class="apilados">
          <button class="boton principal" data-igual="${c.id}" data-clave="igual-${c.id}">${ic("actualizar")}Igual, con los productos de hoy</button>
          <a class="boton" href="#nuevo-${c.id}">${ic("editar")}Tocarlo antes de generar</a></div></section>
        <section><h2>${ic("diseno")}Diseño que usó</h2>${d ? `${dato("color", "Colores", muestra(d) + nombreDiseno(d))}
          ${dato("nombre", "Letra", `<span style="${e(`font-family:${letraDe(d.letra).css}`)}">${e(letraDe(d.letra).nombre)}</span>`)}
          ${dato("recuadro", "Recuadros", `${DISTRIBUCION[d.distribucion]}, ${BORDE[d.borde]}, ${ESQUINAS[d.esquinas]}`)}
          ${dato("portada", "Portada", o.portada ? (portada ? e(portada.nombre) : "Fotos de productos") : "Sin portada")}
          <div class="apilados"><button class="boton" data-adoptar="${c.id}" data-clave="adoptar">${ic("poner")}Usarlo como mi diseño de ahora</button></div>`
          : `<p class="suave">Se generó con una versión anterior del programa, que no guardaba el diseño. El PDF está igual; si hacés uno nuevo, usa tu diseño de ahora.</p>`}</section>
        <section><h2>${ic("producto")}Qué lleva</h2>${dato("catalogo", "Productos", `${TIPOS[c.tipo][0]} (${c.productos})`)}
          ${c.tipo === "novedades" ? dato("fecha", "Cargados", `En los ${o.dias} días anteriores`) : ""}
          ${c.tipo === "seleccion" ? dato("parte", "Partes", nombres(estado.partes, o.partes)) + (o.marca ? dato("marca", "Marca", nombres(estado.marcas, [o.marca])) : "") : ""}
          ${dato("sin-stock", "Sin stock", c.sin_stock ? "Incluidos" : "Afuera")}
          ${o.sacados.length ? dato("sacar", "Sacados", cuantos(o.sacados.length, "producto")) : ""}
          ${dato("precio", "Precios", precios(o))}
          ${dato("indice", "Páginas", `${c.paginas}, ${o.indice ? "con" : "sin"} índice`)}
          <details data-abre="productos"${abiertos.has("productos") ? " open" : ""}><summary data-clave="productos">Ver los productos</summary><ul class="productos-lista se-desliza">${(detalle?.productos || []).map((p) => `<li><span>${e(p.nombre)}<br><span class="suave">${e(p.codigo)}</span></span><button class="icono" data-pagina="${p.pagina}">pág. ${p.pagina}</button></li>`).join("")}</ul></details></section>
      </aside></div>`;
  }

  // --- El nuevo ---
  function empezar(c) {
    const todas = estado.partes.map((p) => p.id);
    const o = c ? structuredClone(c.opciones) : { dias: estado.dias_nuevo, partes: todas, marca: null, sacados: [], precios: "con", ajuste: 0, portada: true, indice: true, aperturas: true };
    // Lo que se borró después ya no se puede elegir.
    o.partes = c?.tipo === "seleccion" ? o.partes.filter((p) => todas.includes(p)) : todas;
    if (!estado.marcas.some((m) => m.id === o.marca)) o.marca = null;
    g = {
      de: c?.nombre, tipo: c?.tipo || "completo", titulo: c?.titulo || "", sin_stock: Boolean(c?.sin_stock),
      portada: c ? c.portada : estado.actual.portada, opciones: o, base: c?.diseno ? c.id : null, retoques: {},
    };
    previa = null;
    abiertos.clear();
    sombra.replaceChildren();
  }
  const delDiseno = () => ({ ...(g.base ? buscar(g.base)?.diseno : null) || estado.actual.campos, ...g.retoques });

  function usarDiseno(valor) {
    cambiar(() => {
      g.base = Number(valor) || null;
      g.retoques = {};
      g.portada = g.base ? buscar(g.base).portada : estado.actual.portada;
    });
  }
  function cambiar(hacer, donde) {
    hacer();
    pintar();
    pedirVista(donde);
  }

  // Lo que se pide mientras hay otro pedido en camino espera: solo importa el último.
  let pedido = 0;
  const datos = (extra) => { const { de, ...resto } = g; return JSON.stringify({ ...resto, ...extra }); };
  async function pedirVista(donde = pagina) {
    const este = ++pedido;
    const cuerpo = new FormData();
    cuerpo.append("datos", datos({ pagina: donde }));
    let r;
    let partes = null;
    try {
      const respuesta = await fetch(raiz.dataset.vista, {
        method: "POST", body: cuerpo, headers: { "X-CSRFToken": $("input[name=csrfmiddlewaretoken]").value },
      });
      r = await respuesta.json();
      if (!respuesta.ok) throw new Error(r.error);
      if (r.html) partes = await armarHoja(r.html, "a { pointer-events: none; }");
    } catch {
      if (este === pedido) avisar("No se pudo mostrar la página. Probá de nuevo.");
      return;
    }
    if (este !== pedido || vista !== "nuevo") return;
    previa = r;
    pagina = r.pagina;
    if (partes) sombra.replaceChildren(...partes);
    pintar();
  }

  const rotulo = (texto, icono) => `<span class="rotulo-opcion">${icono ? ic(icono) : ""}${texto}</span>`;
  // opciones: [valor, texto, icono, estilo]. clave: de las opciones, o "*campo" del diseño.
  const unaDe = (clave, actual, opciones, clase = "") => `<div class="una-de ${clase}">${opciones.map(([valor, texto, icono, estilo = ""]) =>
    `<button data-elige="${clave}" data-valor="${valor}" data-clave="${clave}-${valor}" aria-pressed="${actual === valor}" style="${e(estilo)}">${icono ? ic(icono) : ""}${e(texto)}</button>`).join("")}</div>`;
  const tilde = (clave, puesto, texto) => `<label class="tilde-opcion"><input type="checkbox" data-tilde="${clave}" data-clave="${clave}"${puesto ? " checked" : ""}><span>${texto}</span></label>`;
  const plegado = (clave, titulo, contenido) => `<details data-abre="${clave}"${abiertos.has(clave) ? " open" : ""}><summary data-clave="${clave}">${titulo}</summary>${contenido}</details>`;
  const fuera = (f) => f.ids.every((i) => g.opciones.sacados.includes(i));

  function verNuevo() {
    const o = g.opciones;
    const d = delDiseno();
    const fichas = previa?.fichas || [];
    const sacadas = fichas.filter(fuera).length;
    const nada = previa && !previa.productos;
    const conLogo = (m) => `<span class="logo-marca">${m.logo ? `<img src="${e(m.logo)}" alt="">` : ic("marca")}</span>`;
    return `<header class="cabecera">${aLaLista()}<h1>Nuevo catálogo</h1>${g.de ? `<span class="suave">A partir de “${e(g.de)}”</span>` : ""}</header>
      <div class="diseno"><div class="mesa">${nada ? `<p class="vacio">No queda ningún producto. Cambiá lo que elegiste a la derecha.</p>` : `${pasar(previa?.paginas || 1)}<div id="lugar-hoja"></div>`}</div>
      <aside class="opciones-diseno armado" aria-label="Opciones"><div class="opciones-armado se-desliza">
        <h2>${ic("producto")}Productos</h2>${unaDe("tipo", g.tipo, [["completo", "Todos", "producto"], ["novedades", "Novedades", "nuevo"], ["seleccion", "Elegir", "parte"]])}
        ${g.tipo === "novedades" ? rotulo("Cargados en los últimos", "fecha") + unaDe("dias", o.dias, [...new Set([30, 60, 90, o.dias])].sort((a, b) => a - b).map((n) => [n, `${n} días`])) : ""}
        ${g.tipo === "seleccion" ? `${rotulo("Partes de la bici", "parte")}<div class="secciones">${estado.partes.map((p) => `<button data-parte="${p.id}" data-clave="parte-${p.id}" aria-pressed="${o.partes.includes(p.id)}">${e(p.nombre)}</button>`).join("")}</div>
          ${rotulo("Marca", "marca")}${lista("marca", "Marca", [{ valor: "", texto: "Todas las marcas", dibujo: ic("marca") }, ...estado.marcas.map((m) => ({ valor: String(m.id), texto: m.nombre, dibujo: conLogo(m) }))], String(o.marca || ""))}` : ""}
        ${tilde("sin_stock", g.sin_stock, "Incluir los que no tienen stock")}
        ${fichas.length ? plegado("sacar", `Sacar alguno de los ${fichas.length}${sacadas ? ` · ${cuantos(sacadas, "sacado")}` : ""}`,
          `<ul class="productos-lista se-desliza">${fichas.map((f, i) => `<li><label><input type="checkbox" data-saca="${i}" data-clave="saca-${i}"${fuera(f) ? "" : " checked"}>${e(f.nombre)}</label><span class="suave">${e(f.codigo)}</span></li>`).join("")}</ul>`) : ""}
        <section><h2>${ic("precio")}Precios</h2>${unaDe("precios", o.precios, [["con", "Los de siempre"], ["ajuste", "Con ajuste"], ["sin", "Sin precios"]])}
          ${o.precios === "ajuste" ? `<label class="ajuste">Subir o bajar <input class="campo" data-ajuste data-clave="ajuste" inputmode="numeric" maxlength="4" value="${o.ajuste}" aria-label="Porcentaje"> %</label>
          <p class="suave chico">Solo en este catálogo: el inventario no cambia. Con un menos adelante, baja.</p>` : ""}</section>
        <section><h2>${ic("diseno")}Diseño</h2><p class="suave chico">Arranca con el de:</p>
          ${lista("base", "Diseño", [{ valor: "", texto: "Mi diseño de ahora", dibujo: muestra(estado.actual.campos) },
            ...estado.catalogos.filter((c) => c.diseno).map((c) => ({ valor: String(c.id), texto: `${c.nombre} (${fecha(c.fecha)})`, dibujo: muestra(c.diseno) }))], String(g.base || ""))}
          ${plegado("retocar", `Retocarlo solo para este${Object.keys(g.retoques).length ? " · retocado" : ""}`, `${rotulo("Colores", "color")}
            <div class="combinaciones">${COMBINACIONES.map(([nombre, ...c], i) => `<button data-combinacion="${i}" data-clave="combinacion-${i}" aria-pressed="${nombreDiseno(d) === nombre}"><i>${c.map((x) => `<span style="background:${x}"></span>`).join("")}</i>${nombre}</button>`).join("")}</div>
            ${rotulo("Letra", "nombre")}${unaDe("*letra", d.letra, estado.letras.map((l) => [l.valor, l.nombre, "", `font-family:${l.css}`]))}
            ${rotulo("Foto del producto", "imagen")}${unaDe("*distribucion", d.distribucion, [["izquierda", "Izquierda"], ["derecha", "Derecha"], ["arriba", "Arriba"]])}`)}</section>
        <section><h2>${ic("portada")}Portada y páginas</h2>${rotulo("Título", "nombre")}<input class="campo" data-titulo data-clave="titulo" maxlength="120" value="${e(g.titulo)}" placeholder="${e(previa?.titulo || "")}" aria-label="Título">
          ${tilde("portada", o.portada, "Con portada")}
          ${o.portada ? `<div class="imagenes chicas"><div class="una-imagen"><button class="ver" data-portada="" data-clave="portada-" aria-pressed="${!g.portada}">Fotos de productos</button></div>
            ${estado.imagenes.map((i) => `<div class="una-imagen"><button class="ver" data-portada="${i.id}" data-clave="portada-${i.id}" aria-pressed="${g.portada === i.id}" aria-label="${e(i.nombre)}" title="${e(i.nombre)}"><img src="${e(i.url)}" alt=""></button></div>`).join("")}</div>` : ""}
          ${tilde("indice", o.indice, "Con índice")}${tilde("aperturas", o.aperturas, "Una página para empezar cada parte")}</section></div>
        <div class="pie-armado"><p>${previa ? `<b>${cuantos(previa.productos, "producto")}</b><br>en ${cuantos(previa.paginas, "página")}` : ""}</p>
          <button class="boton principal" data-generar data-clave="generar"${previa && !nada ? "" : " disabled"}>${ic("catalogo")}Generar PDF</button></div></aside></div>`;
  }

  // --- Generar ---
  armando.addEventListener("cancel", (ev) => ev.preventDefault());  // no se puede cortar a la mitad

  async function generar(accion, campos) {
    document.querySelector(".aviso-flotante")?.remove();
    armando.showModal();
    let nuevo = null;
    await guardar(accion, campos, (antes, r) => {
      nuevo = buscar(r.ficha);
      armando.close();
      recien = nuevo.id;
      filtros = { ...SIN_FILTROS };
    });
    if (!nuevo) {
      // El aviso con el motivo quedó adentro del recuadro.
      const aviso = armando.querySelector(".aviso-flotante");
      armando.close();
      if (aviso) document.body.append(aviso);
      return;
    }
    if (location.hash === `#ver-${nuevo.id}`) irA();
    else location.hash = `ver-${nuevo.id}`;
    avisar(`Listo: ${cuantos(nuevo.productos, "producto")} en ${cuantos(nuevo.paginas, "página")}.`, {
      texto: "Abrir PDF", icono: "abrir",
      hacer() { Object.assign(document.createElement("a"), { href: nuevo.pdf, target: "_blank" }).click(); },
    });
  }

  // --- Lo que se toca ---
  function irA() {
    const [, que, id] = location.hash.match(/^#(ver|nuevo)(?:-(\d+))?$/) || [];
    const c = id && buscar(id);
    pagina = 1;
    if (que === "ver" && c) {
      vista = "detalle";
      cual = c.id;
      abiertos.clear();
      pedirDetalle(cual);
    } else if (que === "nuevo" && (c || !id)) {
      vista = "nuevo";
      empezar(c);
      pedirVista();
    } else vista = "lista";
    pintar();
    $("main").scrollTop = 0;
  }
  addEventListener("hashchange", irA);

  function irAPagina(n) {
    if (vista === "nuevo") pedirVista(n);
    else { pagina = n; pintar(); }
  }
  const paginas = () => (vista === "nuevo" ? previa?.paginas || 1 : buscar(cual)?.paginas || 1);

  raiz.addEventListener("click", (ev) => {
    const b = ev.target.closest("button");
    if (!b) return;
    const d = b.dataset;
    if ("limpiar" in d) { filtros = { ...SIN_FILTROS }; pintar(); }
    else if (d.igual) generar("igual", { catalogo: d.igual });
    else if ("generar" in d) {
      // Los que se sacaron de una parte que después no se eligió no cuentan.
      const hay = new Set(previa.fichas.flatMap((f) => f.ids));
      g.opciones.sacados = g.opciones.sacados.filter((i) => hay.has(i));
      generar("generar", { datos: datos() });
    }
    else if (d.adoptar) guardar("adoptar", { catalogo: d.adoptar });
    else if (d.borrar) guardar("borrar", { catalogo: d.borrar }, () => { vista = "lista"; history.replaceState(null, "", "#"); });
    else if (d.pasar) irAPagina(pagina + Number(d.pasar));
    else if (d.pagina) irAPagina(Number(d.pagina));
    else if (d.parte) {
      const p = Number(d.parte);
      cambiar(() => { const o = g.opciones; o.partes = o.partes.includes(p) ? o.partes.filter((x) => x !== p) : [...o.partes, p]; });
    } else if (d.combinacion) {
      const [, color_principal, color_precio, color_fondo] = COMBINACIONES[d.combinacion];
      cambiar(() => Object.assign(g.retoques, { color_principal, color_precio, color_fondo }));
    } else if ("portada" in d) cambiar(() => { g.portada = Number(d.portada) || null; }, 1);
    else if (d.elige) elegir(d.elige, d.valor);
  });

  function elegir(clave, valor) {
    if (clave === "tipo") {
      cambiar(() => {
        g.tipo = valor;
        Object.assign(g.opciones, { sacados: [], indice: valor !== "novedades", aperturas: valor !== "novedades" });
      }, 1);
    } else if (clave.startsWith("*")) {
      // Lo que cambia se ve en una página con productos.
      cambiar(() => { g.retoques[clave.slice(1)] = valor; }, previa?.es === "productos" ? pagina : "productos");
    } else if (clave === "precios") {
      cambiar(() => { g.opciones.precios = valor; }, previa?.es === "productos" ? pagina : "productos");
    } else cambiar(() => { g.opciones[clave] = Number(valor); });
  }

  let reloj;
  raiz.addEventListener("input", (ev) => {
    const x = ev.target;
    const d = x.dataset;
    if (d.filtro) { filtros[d.filtro] = x.value; pintar(); return; }
    if ("titulo" in d) g.titulo = x.value;
    else if ("ajuste" in d) {
      const n = Number(x.value);
      x.setCustomValidity(Number.isInteger(n) && n >= -90 && n <= 300 ? "" : "Un número entero entre -90 y 300.");
      if (!x.reportValidity()) return;
      g.opciones.ajuste = n;
    } else return;
    // Mientras se escribe no se pide una página por letra.
    clearTimeout(reloj);
    const donde = "titulo" in d ? 1 : previa?.es === "productos" ? pagina : "productos";
    reloj = setTimeout(() => { if (vista === "nuevo") pedirVista(donde); }, 350);
  });
  raiz.addEventListener("change", (ev) => {
    const x = ev.target;
    const d = x.dataset;
    if (d.tilde === "sin_stock") cambiar(() => { g.sin_stock = x.checked; });
    else if (d.tilde) cambiar(() => { g.opciones[d.tilde] = x.checked; }, 1);
    else if (d.saca) {
      const { ids } = previa.fichas[d.saca];
      cambiar(() => {
        const otros = g.opciones.sacados.filter((i) => !ids.includes(i));
        g.opciones.sacados = x.checked ? otros : [...otros, ...ids];
      });
    }
  });
  raiz.addEventListener("toggle", (ev) => {
    const clave = ev.target.dataset?.abre;
    if (clave) abiertos[ev.target.open ? "add" : "delete"](clave);
  }, true);
  document.addEventListener("keydown", (ev) => {
    if (vista === "lista" || armando.open || ev.ctrlKey || ev.altKey || ev.metaKey || ev.target.closest?.("input, [data-lista]")) return;
    const n = pagina + ({ ArrowRight: 1, ArrowLeft: -1 }[ev.key] || 0);
    if (n !== pagina && n >= 1 && n <= paginas()) irAPagina(n);
  });

  irA();
});
