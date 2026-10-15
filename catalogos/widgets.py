from django import forms


class SelectorDeImagen(forms.RadioSelect):
    """Elegir una imagen de la biblioteca viendo las miniaturas, no una lista de nombres."""

    template_name = "catalogos/widgets/selector_imagen.html"
    option_template_name = "catalogos/widgets/opcion_imagen.html"

    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        opcion = super().create_option(name, value, label, selected, index, subindex, attrs)
        instancia = getattr(value, "instance", None)
        opcion["imagen_url"] = instancia.imagen.url if instancia and instancia.imagen else ""
        return opcion
