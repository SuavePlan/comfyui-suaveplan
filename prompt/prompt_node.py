from comfy_api.latest import io

from .templating import named, substitute

SuaveplanPipe = io.Custom("SUAVEPLAN_PIPE")


def variable_inputs():
    """Growing inputs for pipes and strings."""
    connections = io.Autogrow.TemplatePrefix(io.AnyType.Input("value"), prefix="value", min=0, max=100)
    return io.Autogrow.Input("inputs", template=connections)


def names_input():
    # {"value0": "variable name"}, filled in by web/suaveplan.js when the workflow is queued
    return io.String.Input("names", default="", optional=True, socketless=True)


class SuaveplanPrompt(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="SuaveplanPrompt",
            display_name="SuavePlan Prompt",
            category="suaveplan",
            description="Fill {{variables}} in a prompt from connected pipes and strings.",
            inputs=[
                variable_inputs(),
                io.String.Input("prompt", multiline=True, dynamic_prompts=False, default=""),
                names_input(),
            ],
            outputs=[
                io.String.Output(display_name="prompt"),
                SuaveplanPipe.Output(display_name="pipe"),
            ],
        )

    @classmethod
    def execute(cls, inputs: dict, prompt: str, names: str = ""):
        pipe = named(inputs, names)
        return io.NodeOutput(substitute(prompt, pipe), pipe)
