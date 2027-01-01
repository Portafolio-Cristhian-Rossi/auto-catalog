"use strict";

// Diseño: se toca la página del catálogo y a la derecha aparecen las opciones de lo tocado.
// La página la arma el programa con la plantilla del PDF. Cómo se guarda está en pantalla.js.
document.addEventListener("DOMContentLoaded", () => {
  const $ = (s) => document.querySelector(s);
  const raiz = $("#diseno");
  const hoja = $("#hoja");
  const opciones = $("#opciones");
  const PAGINAS = ["productos", "portada", "indice", "secciones"];
  let estado = JSON.parse($("#estado").textContent);
  let pagina = "";
  let seccion = estado.secciones[0]?.id;
  let elegida = "";  // la cosa (ver COSAS) con las opciones abiertas

  const { guardar, pintar } = crearPantalla({
    direccion: raiz.dataset.accion,
    recibir(nuevo) { const antes = estado; estado = nuevo; return antes; },
    dibujar() {
      const alto = opciones.scrollTop;
      opciones.innerHTML = panel();
      opciones.scrollTop = alto;
      $("#deshacer").disabled = !estado.pasos;
      $(".menu-panel b").textContent = estado.valores.nombre_negocio;
      mostrarHoja();
    },
  });

  let reloj;
  function guardado() {
    $("#guardado").innerHTML = `${ic("listo")}Guardado`;
    clearTimeout(reloj);
    reloj = setTimeout(() => { $("#guardado").textContent = ""; }, 2000);
  }
  const mandar = (accion, datos) => guardar(accion, datos, guardado);
  const cambiar = (campos) => mandar("cambiar", campos);

  // --- La hoja ---
  // Va en un shadow DOM: su CSS y el de la pantalla no se mezclan.
  const CONTORNOS = `
    .cuerpo { transform-origin: 0 0; width: 210mm; }
    .cuerpo * { cursor: pointer; }
    .toca { outline: .7mm dashed #2b8fc7 !important; outline-offset: .6mm; }
    .elegido { outline: .8mm solid #0b5f8d !important; outline-offset: .6mm; }
    :is(.pagina, .fondo):is(.toca, .elegido) { outline-offset: -1mm; }
    .ficha:is(.toca, .elegido) { outline-offset: -.3mm; }
    .sello { touch-action: none; cursor: grab; }
    .sello.llevando { cursor: grabbing; z-index: 5; box-shadow: 0 1mm 3mm #0006; }`;
  const sombra = hoja.attachShadow({ mode: "open" });
  let cuerpo = null;
  let mostrada = "";  // qué se ve, para no pedir de nuevo lo mismo
  let pedido = 0;
  let arrastrando = false;

  async function mostrarHoja() {
    const cual = pagina === "secciones" ? `seccion-${seccion}` : pagina;
    const clave = JSON.stringify([cual, estado.valores, estado.archivos, estado.aperturas]);
    if (clave === mostrada || arrastrando) { marcar(); return; }
    mostrada = clave;
    const este = ++pedido;
    if (pagina === "secciones" && !seccion) { sombra.replaceChildren(); cuerpo = null; return; }
    let texto;
    try {
      const r = await fetch(`${raiz.dataset.hoja}?pagina=${cual}`);
      if (!r.ok) throw new Error(r.status);
      texto = await r.text();
    } catch {
      if (este !== pedido) return;
      mostrada = "";
      $("#pista").textContent = "No se pudo mostrar la página. Probá de nuevo.";
      return;
    }
    const doc = new DOMParser().parseFromString(texto, "text/html");
    const estilo = document.createElement("style");
    estilo.textContent = [...doc.querySelectorAll("style")].map((s) => s.textContent).join("\n")
      .replace(":root {", ":host {").replace("\nbody {", "\n.cuerpo {") + CONTORNOS;
    const nuevo = document.createElement("div");
    nuevo.className = `cuerpo ${doc.body.className}`;
    nuevo.append(...[...doc.body.children].map((x) => document.importNode(x, true)));
    // Se cambia cuando las fotos están listas: así no parpadea.
    await Promise.race([
      Promise.all([...nuevo.querySelectorAll("img")].map((i) => i.decode().catch(() => {}))),
      new Promise((listo) => setTimeout(listo, 1500)),
    ]);
    if (este !== pedido) return;
    if (arrastrando) { mostrada = ""; return; }
    cuerpo = nuevo;
    sombra.replaceChildren(estilo, cuerpo);
    hoja.classList.toggle("entera", pagina === "portada" || pagina === "secciones");
    marcar();
    medir();
  }

  function medir() {
    if (!cuerpo) return;
    const zoom = hoja.clientWidth / cuerpo.offsetWidth;
    cuerpo.style.transform = `scale(${zoom})`;
    hoja.style.height = `${cuerpo.firstElementChild.offsetHeight * zoom}px`;
  }
  new ResizeObserver(medir).observe(hoja);

  // Qué es cada cosa de la página: gana la primera que coincide.
  const TOCAR = [
    [".sello.nuevo", "nuevo"],
    [".sello.agotado, .banda-sin-stock, .rotulo-sin-stock", "sin_stock"],
    [".pedir, .escribinos", "whatsapp"],
    [".precio, .precio-version span", "precio"],
    [".marca, .logo-principal", "negocio"],
    [".encabezado, .ficha .tipo, .lateral, .franja, .num-grande, .num-banda, .rotulo", "principal"],
    [".ficha h3, .ficha .texto, .ficha .codigo, .ficha .version, .ficha .codigo-version", "letra"],
    [".ficha", "recuadro"],
    [".bosquejo, .indice ol", "bici"],
    [".fondo, .collage, .imagen-seccion, .banda", "imagen"],
    [".pagina", "fondo"],
  ];
  function tocado(el) {
    for (const [selector, cosa] of TOCAR) {
      const x = el.closest?.(selector);
      if (x) return [x, cosa];
    }
    return [];
  }
  const sacar = (clase) => sombra.querySelectorAll(`.${clase}`).forEach((x) => x.classList.remove(clase));

  function marcar() {
    sacar("elegido");
    const selector = TOCAR.find(([, cosa]) => cosa === elegida)?.[0];
    if (!selector) return;
    [...sombra.querySelectorAll(selector)].filter((x) => tocado(x)[1] === elegida)
      .slice(0, elegida === "letra" ? 3 : undefined).forEach((x) => x.classList.add("elegido"));
  }

  function pista() {
    $("#pista").textContent = `Tocá en la página lo que quieras cambiar.${pagina === "productos" ? " Los sellos se arrastran a otra esquina." : ""}`;
  }
  sombra.addEventListener("mouseover", (ev) => {
    sacar("toca");
    const [x, cosa] = tocado(ev.target);
    if (!x) return;
    x.classList.add("toca");
    $("#pista").innerHTML = `${ic(COSAS[cosa].icono)}<b>${COSAS[cosa].nombre}</b> Tocá para cambiarlo`;
  });
  hoja.addEventListener("mouseleave", () => { sacar("toca"); pista(); });

  let recienSoltado = false;
  sombra.addEventListener("click", (ev) => {
    ev.preventDefault();  // los links del catálogo no llevan a ningún lado
    if (recienSoltado) return;
    const [, cosa] = tocado(ev.target);
    if (cosa) elegir(cosa);
  });
  sombra.addEventListener("pointerdown", (ev) => {
    const sello = ev.target.closest(".sello");
    if (!sello || ev.button) return;
    ev.preventDefault();
    const cosa = sello.classList.contains("nuevo") ? "nuevo" : "sin_stock";
    const zoom = hoja.clientWidth / cuerpo.offsetWidth;
    const mover = (m) => {
      const [dx, dy] = [m.clientX - ev.clientX, m.clientY - ev.clientY];
      if (!arrastrando && Math.hypot(dx, dy) < 5) return;
      arrastrando = true;
      sello.classList.add("llevando");
      sello.style.transform = `translate(${dx / zoom}px, ${dy / zoom}px)`;
    };
    const soltar = (m) => {
      removeEventListener("pointermove", mover);
      removeEventListener("pointerup", soltar);
      removeEventListener("pointercancel", soltar);
      if (!arrastrando) return;
      arrastrando = false;
      recienSoltado = true;
      setTimeout(() => { recienSoltado = false; });
      const s = sello.getBoundingClientRect();
      const f = sello.parentElement.getBoundingClientRect();
      const esquina = (s.y + s.height / 2 > f.y + f.height / 2 ? "b" : "a") + (s.x + s.width / 2 > f.x + f.width / 2 ? "d" : "i");
      sello.classList.remove("llevando");
      elegida = cosa;
      if (m.type === "pointercancel" || esquina === estado.valores[`${cosa}_esquina`]) {
        sello.style.transform = "";
        pintar();
      } else {
        cambiar({ [`${cosa}_esquina`]: esquina });
      }
    };
    addEventListener("pointermove", mover);
    addEventListener("pointerup", soltar);
    addEventListener("pointercancel", soltar);
  });

  // Mientras se escribe o se busca un color se ve en la hoja; se guarda al terminar.
  const TEXTOS = {
    nombre_negocio: ".marca", nuevo_texto: ".sello.nuevo",
    sin_stock_texto: ".sello.agotado, .banda-sin-stock, .rotulo-sin-stock",
  };
  const VARIABLES = {
    color_principal: "principal", color_precio: "precio", color_fondo: "fondo-pagina",
    color_whatsapp: "whatsapp", nuevo_color: "nuevo", sin_stock_color: "sin-stock",
  };
  function probar(campo, valor) {
    mostrada = "";
    if (TEXTOS[campo]) sombra.querySelectorAll(TEXTOS[campo]).forEach((x) => { x.textContent = valor; });
    if (VARIABLES[campo]) cuerpo?.style.setProperty(`--${VARIABLES[campo]}`, valor);
  }

  // --- Las opciones ---
  const imagenDe = () => (pagina === "portada" ? estado.valores.portada : estado.aperturas[seccion]);
  const COSAS = {
    imagen: { nombre: "Imagen de la página", icono: "imagen", en: ["portada", "secciones"], dice: () => estado.imagenes.find((i) => i.id === imagenDe())?.nombre || "fotos de productos" },
    bici: { nombre: "Dibujo de la bici", icono: "parte", en: ["indice"], dice: () => (estado.valores.indice_con_bosquejo ? "se muestra" : "solo la lista") },
    negocio: { nombre: "Nombre y logo", icono: "negocio", en: PAGINAS },
    principal: { nombre: "Color principal", icono: "color", en: PAGINAS, color: "color_principal" },
    fondo: { nombre: "Fondo de la página", icono: "color", en: PAGINAS, color: "color_fondo" },
    recuadro: { nombre: "Recuadro del producto", icono: "recuadro", en: ["productos"], dice: () => ({ izquierda: "foto a la izquierda", derecha: "foto a la derecha", arriba: "foto arriba" }[estado.valores.distribucion]) },
    letra: { nombre: "Letra", icono: "nombre", en: PAGINAS, dice: () => estado.letras.find((l) => l.valor === estado.valores.letra).nombre },
    precio: { nombre: "Precio", icono: "precio", en: ["productos"], color: "color_precio" },
    nuevo: { nombre: "Sello de nuevo", icono: "nuevo", en: ["productos"], dice: () => (estado.archivos.nuevo_imagen ? "imagen propia" : estado.valores.nuevo_texto) },
    sin_stock: { nombre: "Aviso de sin stock", icono: "sin-stock", en: ["productos"], dice: () => (estado.archivos.sin_stock_imagen ? "imagen propia" : estado.valores.sin_stock_texto) },
    whatsapp: { nombre: "Botón de WhatsApp", icono: "whatsapp", en: PAGINAS, dice: () => (estado.valores.whatsapp ? "activado" : "apagado") },
  };
  // Nombre, color principal, del precio y del fondo.
  const COMBINACIONES = [
    ["Clásico", "#d62828", "#bfe6fa", "#ffffff"], ["Mar", "#0b5f8d", "#ffe08a", "#ffffff"],
    ["Monte", "#2f6b3a", "#f3dfa2", "#ffffff"], ["Noche", "#f59f00", "#ffe08a", "#1d2126"],
    ["Arena", "#a4501f", "#f4d6b0", "#fbf6ee"], ["Sobrio", "#3d464b", "#e3e8ea", "#ffffff"],
  ];
  const DE_SELLO = ["#d62828", "#f59f00", "#2f6b3a", "#0b5f8d", "#5b3a8c", "#1d1d1d", "#6b6b6b"];
  const COLORES = {
    color_principal: ["#d62828", "#a4501f", "#f59f00", "#2f6b3a", "#0b7a5b", "#0b5f8d", "#5b3a8c", "#1d1d1d"],
    color_precio: ["#bfe6fa", "#ffe08a", "#cdeec0", "#f4d6b0", "#fbc6c6", "#e3e8ea", "#d62828", "#1d1d1d"],
    color_fondo: ["#ffffff", "#f5f5f3", "#fbf6ee", "#eaf6fd", "#1d2126", "#14324a"],
    color_whatsapp: ["#0b7a5b", "#25a35a", "#0b5f8d", "#1d1d1d", "#d62828"],
    nuevo_color: DE_SELLO, sin_stock_color: DE_SELLO,
  };

  const rotulo = (texto, icono) => `<span class="rotulo-opcion">${icono ? ic(icono) : ""}${texto}</span>`;
  const colores = (campo) => {
    const v = estado.valores[campo].toLowerCase();
    return `<div class="colores">${COLORES[campo].map((c) => `<button data-pon="${campo}" data-valor="${c}" data-clave="${campo}-${c}" style="background:${c}" aria-label="Color ${c}" aria-pressed="${c === v}"></button>`).join("")}
      <label class="otro-color${COLORES[campo].includes(v) ? "" : " puesto"}" title="Otro color"><input type="color" data-campo="${campo}" value="${v}" aria-label="Otro color"></label></div>`;
  };
  // lista: [valor, texto, dibujo, estilo]
  const elegirUna = (campo, lista, clase = "") => `<div class="una-de ${clase}">${lista.map(([valor, texto, dibujo = "", estilo = ""]) =>
    `<button data-pon="${campo}" data-valor="${valor}" data-clave="${campo}-${valor}" aria-pressed="${estado.valores[campo] === valor}" style="${e(estilo)}">${dibujo}${e(texto)}</button>`).join("")}</div>`;
  const campo = (nombre, largo, etiqueta, extra = "") =>
    `<input class="campo" data-campo="${nombre}" data-clave="${nombre}" maxlength="${largo}" value="${e(estado.valores[nombre])}" aria-label="${etiqueta}"${extra}>`;
  const subir = (texto, atributo) => `<label class="boton">${ic("subir")}${texto}<input type="file" accept="image/*" ${atributo}></label>`;
  const tilde = (nombre, texto, ayuda) => `<label class="tilde-opcion"><input type="checkbox" data-tilde="${nombre}" data-clave="${nombre}"${estado.valores[nombre] ? " checked" : ""}><span>${texto}<br><span class="suave chico">${ayuda}</span></span></label>`;
  const combinaciones = () => `<section><b>Combinaciones listas</b><p class="suave chico">Cambian juntos el color principal, el del precio y el fondo.</p>
    <div class="combinaciones">${COMBINACIONES.map(([nombre, ...c], i) => `<button data-combinacion="${i}" data-clave="combinacion-${i}"><i>${c.map((x) => `<span style="background:${x}"></span>`).join("")}</i>${nombre}</button>`).join("")}</div></section>`;

  const esquema = (x) => `<svg class="esquema" viewBox="0 0 72 50" aria-hidden="true">${x}</svg>`;
  const FOTO = 'rx="3" fill="#bfe6fa"';
  const RENGLONES = 'stroke="#8b9499" stroke-width="3"';
  const DISTRIBUCIONES = [
    ["izquierda", "Izquierda", esquema(`<rect x="6" y="8" width="26" height="34" ${FOTO}/><path d="M38 14h28M38 23h22M38 32h25" ${RENGLONES}/>`)],
    ["derecha", "Derecha", esquema(`<rect x="40" y="8" width="26" height="34" ${FOTO}/><path d="M6 14h28M6 23h22M6 32h25" ${RENGLONES}/>`)],
    ["arriba", "Arriba", esquema(`<rect x="12" y="5" width="48" height="23" ${FOTO}/><path d="M8 35h56M8 43h40" ${RENGLONES}/>`)],
  ];
  const caja = (estilo) => `<span class="esquema" style="${estilo}"></span>`;
  const aa = (px) => `<span style="font-size:${px}px">Aa</span>`;
  const FORMAS = {
    nuevo: [["etiqueta", "Etiqueta"], ["pastilla", "Pastilla"], ["circulo", "Círculo"], ["cinta", "Cinta"]],
    sin_stock: [["diagonal", "Inclinada"], ["recta", "Recta"], ["etiqueta", "Etiqueta"]],
  };
  const ESQUINAS = [["ai", "Arriba a la izquierda"], ["ad", "Arriba a la derecha"], ["bi", "Abajo a la izquierda"], ["bd", "Abajo a la derecha"]];

  function sello(cosa) {
    const v = estado.valores;
    const propia = estado.archivos[`${cosa}_imagen`];
    const franja = cosa === "sin_stock" && !propia && v.sin_stock_forma !== "etiqueta";
    const muestra = cosa === "nuevo" ? "NUEVO" : "NO HAY";
    return `${propia ? `<div class="muestra-archivo"><img src="${e(propia)}" alt="Imagen propia"></div>
      <div class="botones"><button class="boton" data-quitar="${cosa}_imagen">${ic("cerrar")}Volver al texto</button></div>`
      : `${rotulo("Texto", "nombre")}${campo(`${cosa}_texto`, cosa === "nuevo" ? 14 : 20, "Texto")}
      ${rotulo("Forma")}${elegirUna(`${cosa}_forma`, FORMAS[cosa].map(([f, t]) => [f, t, `<span class="forma ${f}" style="background:${v[`${cosa}_color`]}">${muestra}</span>`]), cosa === "nuevo" ? "de-a-dos" : "")}
      ${rotulo("Color", "color")}${colores(`${cosa}_color`)}`}
    ${franja ? "" : `${rotulo("Lugar en la foto")}<div class="lugar">${ic("imagen")}${ESQUINAS.map(([l, t]) =>
      `<button class="${l}" data-pon="${cosa}_esquina" data-valor="${l}" data-clave="${cosa}-${l}" aria-label="${t}" title="${t}" aria-pressed="${v[`${cosa}_esquina`] === l}"></button>`).join("")}</div><p class="suave chico">También lo podés arrastrar en la página.</p>`}
    <section>${propia ? "" : `<p class="suave chico">¿Tenés tu propio sello? Mejor en PNG con fondo transparente.</p>`}
      <div class="botones">${subir(propia ? "Cambiar imagen" : "Usar una imagen propia", `data-archivo="${cosa}_imagen"`)}</div></section>`;
  }

  const OPCIONES = {
    negocio() {
      const propio = estado.archivos.logo;
      const logo = propio || estado.logo_local;
      return `${rotulo("Nombre del negocio", "nombre")}${campo("nombre_negocio", 60, "Nombre del negocio")}
        <p class="suave chico">Aparece en el menú y, si no hay logo, en el catálogo.</p>
        ${rotulo("Logo", "imagen")}<div class="muestra-archivo">${logo ? `<img src="${e(logo)}" alt="Logo">` : "Sin logo: se escribe el nombre"}</div>
        <div class="botones">${subir(logo ? "Cambiar logo" : "Subir logo", 'data-archivo="logo"')}${propio ? `<button class="icono" data-quitar="logo">${ic("cerrar")}Quitar logo</button>` : ""}</div>`;
    },
    principal: () => `<p class="suave">El de los títulos de sección, las líneas y los detalles.</p>${rotulo("Color", "color")}${colores("color_principal")}${combinaciones()}`,
    fondo: () => `<p class="suave">Si elegís uno oscuro, los textos se aclaran solos.</p>${rotulo("Color", "color")}${colores("color_fondo")}${combinaciones()}`,
    precio: () => `<p class="suave">El fondo del precio. El número se pone blanco o negro solo, para que se lea.</p>${rotulo("Color", "color")}${colores("color_precio")}`,
    recuadro: () => `${rotulo("Foto", "imagen")}${elegirUna("distribucion", DISTRIBUCIONES)}
      ${rotulo("Borde", "recuadro")}${elegirUna("borde", [["sin", "Sin borde", caja("border-color:transparent;background:#f4f6f7")], ["fino", "Gris fino", caja("")], ["color", "De color", caja(`border:3px solid ${estado.valores.color_principal}`)]])}
      ${rotulo("Esquinas")}${elegirUna("esquinas", [["rectas", "Rectas", caja("border-radius:0")], ["suaves", "Suaves", caja("border-radius:8px")], ["redondas", "Redondas", caja("border-radius:18px")]])}`,
    letra: () => `${rotulo("Tipo de letra", "nombre")}${elegirUna("letra", estado.letras.map((l) => [l.valor, l.nombre, "", `font-family:${l.css}`]), "de-a-dos letras")}
      ${rotulo("Tamaño en los productos")}${elegirUna("tamano_letra", [["chica", "Chica", aa(14)], ["normal", "Normal", aa(19)], ["grande", "Grande", aa(25)]])}`,
    nuevo: () => `<p class="suave">Lo llevan los productos de los últimos ${estado.dias_nuevo} días.</p>${sello("nuevo")}`,
    sin_stock: () => `<p class="suave">Sale cuando incluís en el catálogo los que no tienen stock.</p>${sello("sin_stock")}`,
    whatsapp: () => `<p class="suave">Cada producto lleva un botón que abre WhatsApp con el pedido escrito.</p>
      ${rotulo("Número", "whatsapp")}<input class="campo" data-campo="whatsapp" data-clave="whatsapp" maxlength="30" value="${estado.valores.whatsapp ? `+${e(estado.valores.whatsapp)}` : ""}" placeholder="+598 99 123 456" aria-label="Número de WhatsApp">
      <p class="suave chico">Con código de país. Si lo dejás vacío, el catálogo sale sin botones.</p>
      ${estado.valores.whatsapp ? rotulo("Color del botón", "color") + colores("color_whatsapp") : ""}`,
    imagen() {
      const puesta = imagenDe();
      return `<p class="suave">${pagina === "portada" ? "La portada de los catálogos que generes. Al generar uno podés elegir otra." : `La página con la que empieza <b>${e(estado.secciones.find((s) => s.id === seccion).nombre)}</b>.`}</p>
        <div class="imagenes"><div class="una-imagen"><button class="ver" data-imagen="" data-clave="imagen-" aria-pressed="${!puesta}">Sin imagen: con fotos de productos</button><small>Automática</small></div>
        ${estado.imagenes.map((i) => `<div class="una-imagen"><button class="ver" data-imagen="${i.id}" data-clave="imagen-${i.id}" aria-pressed="${puesta === i.id}" aria-label="Usar ${e(i.nombre)}"><img src="${e(i.url)}" alt=""></button>
          <input class="nombre-editable" data-nombre="${i.id}" data-clave="nombre-${i.id}" maxlength="80" value="${e(i.nombre)}" title="${e(i.nombre)}" aria-label="Nombre de ${e(i.nombre)}">
          <button class="quita" data-borrar="${i.id}" aria-label="Borrar ${e(i.nombre)}" title="Borrar">${ic("borrar")}</button></div>`).join("")}
        <label class="sube">${ic("subir")}Subir una<input type="file" accept="image/*" data-subir-imagen></label></div>
        <p class="suave chico">Conviene vertical, como una hoja A4. Las imágenes sirven para la portada y para cualquier sección.</p>
        ${puesta ? tilde("textos_sobre_imagenes", "Escribir el título encima", "Sacalo si tus imágenes ya traen el texto. Vale para la portada y las secciones.") : ""}`;
    },
    bici: () => `${tilde("indice_con_bosquejo", "Mostrar la bici con sus partes", "Sin la bici queda solo la lista de secciones.")}
      ${estado.valores.indice_con_bosquejo ? `<section><p class="suave">El dibujo y los recuadros se acomodan en Estructura.</p><div class="botones">${aEstructura()}</div></section>` : ""}`,
  };
  const aEstructura = () => `<a class="boton" href="${raiz.dataset.estructura}">${ic("estructura")}Ir a Estructura</a>`;

  function panel() {
    if (pagina === "secciones" && !seccion) {
      return `<h2>${ic("parte")}Todavía no hay secciones</h2><p class="suave">Cada parte de la bici es una sección del catálogo.</p><div class="botones">${aEstructura()}</div>`;
    }
    const secciones = pagina !== "secciones" ? "" : `<div class="secciones" role="group" aria-label="Sección">${estado.secciones.map((s, i) =>
      `<button data-seccion="${s.id}" data-clave="seccion-${s.id}" aria-pressed="${s.id === seccion}">${i + 1}. ${e(s.nombre)}${estado.aperturas[s.id] ? ic("imagen") : ""}</button>`).join("")}</div>`;
    if (elegida) {
      return `${secciones}<button class="icono volver" data-cosa="">${ic("volver")}Todo lo que se puede cambiar</button>
        <h2>${ic(COSAS[elegida].icono)}${COSAS[elegida].nombre}</h2>${OPCIONES[elegida]()}`;
    }
    const cosas = Object.entries(COSAS).filter(([, c]) => c.en.includes(pagina));
    return `${secciones}<h2>${ic("diseno")}Qué se puede cambiar</h2><p class="suave">Tocalo en la página o elegilo de acá.</p>
      <div class="cosas">${cosas.map(([clave, c]) => `<button class="cosa" data-cosa="${clave}" data-clave="cosa-${clave}">${ic(c.icono)}${c.nombre}<span class="suave">${c.color ? `<span class="bolita" style="background:${estado.valores[c.color]}"></span>` : c.dice ? e(c.dice()) : ""}</span></button>`).join("")}</div>${combinaciones()}`;
  }

  function elegir(cosa) {
    elegida = cosa;
    pintar();
    opciones.scrollTop = 0;
  }

  // --- Lo que se toca ---
  function irA() {
    const pedida = location.hash.slice(1);
    pagina = PAGINAS.includes(pedida) ? pedida : "productos";
    elegida = pagina === "portada" || pagina === "secciones" ? "imagen" : "";
    document.querySelectorAll(".solapas a").forEach((a) => {
      if (a.hash === `#${pagina}`) a.setAttribute("aria-current", "page");
      else a.removeAttribute("aria-current");
    });
    pista();
    pintar();
    opciones.scrollTop = $("main").scrollTop = 0;
  }
  addEventListener("hashchange", irA);

  $("#deshacer").addEventListener("click", () => mandar("deshacer"));
  $("#original").addEventListener("click", () => mandar("original"));
  const donde = () => (pagina === "portada" ? "portada" : seccion);

  opciones.addEventListener("click", (ev) => {
    const b = ev.target.closest("button");
    if (!b) return;
    const d = b.dataset;
    if ("cosa" in d) elegir(d.cosa);
    else if (d.pon) cambiar({ [d.pon]: d.valor });
    else if (d.combinacion) {
      const [, color_principal, color_precio, color_fondo] = COMBINACIONES[d.combinacion];
      cambiar({ color_principal, color_precio, color_fondo });
    } else if (d.seccion) { seccion = Number(d.seccion); pintar(); }
    else if ("imagen" in d) mandar("imagen", { donde: donde(), imagen: d.imagen });
    else if (d.borrar) mandar("borrar-imagen", { imagen: d.borrar });
    else if (d.quitar) mandar("archivo", { campo: d.quitar });
  });
  opciones.addEventListener("input", (ev) => {
    if (ev.target.dataset.campo) probar(ev.target.dataset.campo, ev.target.value);
  });
  opciones.addEventListener("change", (ev) => {
    const x = ev.target;
    const d = x.dataset;
    if (d.campo) cambiar({ [d.campo]: x.value });
    else if (d.tilde) cambiar({ [d.tilde]: x.checked ? "1" : "0" });
    else if (d.nombre) mandar("nombre-imagen", { imagen: d.nombre, nombre: x.value });
    else if (x.type === "file" && x.files[0]) {
      if (d.archivo) mandar("archivo", { campo: d.archivo, archivo: x.files[0] });
      else mandar("subir-imagen", { donde: donde(), archivo: x.files[0] });
    }
  });
  opciones.addEventListener("keydown", (ev) => {
    if (ev.key === "Enter" && ev.target.matches("input:not([type=file], [type=checkbox])")) ev.target.blur();
  });

  irA();
});
