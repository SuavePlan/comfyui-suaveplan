from collections.abc import Mapping

from comfy_api.latest import io, ui

from ..prompt.prompt_node import names_input, variable_inputs
from ..prompt.templating import named


def describe(variables, prefix=""):
    """A "name = value" line for everything a {{name}} could reach."""
    for key, value in variables.items():
        name = f"{prefix}{key}"
        if isinstance(value, Mapping) and value:
            yield from describe(value, f"{name}.")
        elif isinstance(value, (str, int, float)):  # what substitute() accepts
            yield f"{name} = {value}"
        else:
            yield f"{name} = (not usable as text)"


class SuaveplanDebug(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="SuaveplanDebug",
            display_name="SuavePlan Debug",
            category="suaveplan",
            description="Show every {{variable}} the connected pipes and strings offer, with its value.",
            inputs=[variable_inputs(), names_input()],
            is_output_node=True,
        )

    @classmethod
    def execute(cls, inputs: dict | None = None, names: str = ""):
        return io.NodeOutput(ui=ui.PreviewText("\n".join(describe(named(inputs or {}, names)))))
