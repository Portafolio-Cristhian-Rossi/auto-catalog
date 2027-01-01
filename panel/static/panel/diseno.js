"use strict";

// Vista previa del diseño: con cada cambio pide la página armada con el formulario tal
// como está, sin guardar. Es la misma plantilla que usa el PDF.
document.addEventListener("DOMContentLoaded", () => {
  const form = document.getElementById("disenocatalogo_form");
  const vista = document.getElementById("vista-previa");
  const pagina = document.getElementById("vista-pagina");
  const hoja = vista.querySelector(".hoja");
  const estado = document.getElementById("vista-estado");
  const ANCHO = 794;  // A4 a 96 ppp
  let reloj = null;
  let pedido = null;

  const escalar = () => hoja.style.setProperty("--zoom", hoja.clientWidth / ANCHO);
  new ResizeObserver(escalar).observe(hoja);

  async function actualizar() {
    if (pedido) pedido.abort();
    const este = pedido = new AbortController();
    const datos = new FormData(form);
    datos.set("pagina", pagina.value);
    try {
      const r = await fetch(vista.dataset.url, { method: "POST", body: datos, signal: este.signal });
      if (!r.ok) throw new Error(r.status);
      const html = await r.text();
      // Se carga aparte y se cambia cuando está lista: así no parpadea.
      const marco = document.createElement("iframe");
      marco.title = "Vista previa";
      marco.tabIndex = -1;
      marco.setAttribute("sandbox", "allow-same-origin");  // sin scripts, pero con las fotos
      marco.addEventListener("load", () => {
        if (este !== pedido) { marco.remove(); return; }
        hoja.querySelectorAll("iframe").forEach((m) => { if (m !== marco) m.remove(); });
        marco.classList.add("lista");
      });
      marco.srcdoc = html;
      hoja.append(marco);
      estado.textContent = "Los cambios se aplican recién al guardar.";
    } catch (error) {
      if (error.name !== "AbortError") estado.textContent = "No se pudo armar la vista previa.";
    }
  }
  function pronto() {
    clearTimeout(reloj);
    reloj = setTimeout(actualizar, 200);
  }

  // Muestra la página que corresponde a lo que se está tocando.
  function paginaDe(el) {
    const fila = el.closest("tr.form-row");
    const seccion = fila && fila.querySelector("select[name$=-sistema]");
    if (seccion) return seccion.value && `seccion-${seccion.value}`;
    const grupo = el.closest("fieldset[class*=ver-]");
    return grupo && grupo.className.match(/ver-(\w+)/)[1];
  }
  function seguir(e) {
    const nueva = paginaDe(e.target);
    if (nueva) pagina.value = nueva;
    pronto();
  }
  form.addEventListener("input", seguir);
  form.addEventListener("change", seguir);
  form.addEventListener("toggle", (e) => { if (e.target.open) seguir(e); }, true);
  pagina.addEventListener("change", actualizar);

  // Al cerrar el recuadro del "+", la imagen nueva ya está elegida.
  const cerrar = window.cerrarRecuadro;
  window.cerrarRecuadro = () => { cerrar(); pronto(); };

  document.getElementById("aspecto-original").addEventListener("click", () => {
    form.querySelectorAll("[data-original]").forEach((c) => { c.value = c.dataset.original; });
    for (const nombre of ["nuevo_imagen", "sin_stock_imagen"]) {
      form.elements[nombre].value = "";
      const quitar = form.elements[`${nombre}-clear`];
      if (quitar) quitar.checked = true;
    }
    pronto();
  });

  escalar();
  actualizar();
});
