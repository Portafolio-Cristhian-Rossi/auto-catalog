from django import forms


class SelectorDeImagen(forms.RadioSelect):
    """Elegir una imagen de la biblioteca viendo las miniaturas, no una lista de nombres.

    La opción vacía muestra texto_sin_imagen, o la miniatura de imagen_por_defecto_url
    si se pasa (por ejemplo, el dibujo estándar de la bici).
    """

    template_name = "catalogos/widgets/selector_imagen.html"
    option_template_name = "catalogos/widgets/opcion_imagen.html"

    def __init__(self, *args, texto_sin_imagen="Sin imagen: fotos de productos", imagen_por_defecto_url="", **kwargs):
        super().__init__(*args, **kwargs)
        self.texto_sin_imagen = texto_sin_imagen
        self.imagen_por_defecto_url = imagen_por_defecto_url

    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        opcion = super().create_option(name, value, label, selected, index, subindex, attrs)
        instancia = getattr(value, "instance", None)
        if instancia and instancia.imagen:
            opcion["imagen_url"] = instancia.imagen.url
        else:
            opcion["imagen_url"] = self.imagen_por_defecto_url
        opcion["texto_sin_imagen"] = self.texto_sin_imagen
        return opcion
