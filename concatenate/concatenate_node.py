from comfy_api.latest import io


class SuaveplanConcatenate(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        strings = io.Autogrow.TemplatePrefix(io.String.Input("string"), prefix="string", min=0, max=100)
        return io.Schema(
            node_id="SuaveplanConcatenate",
            display_name="SuavePlan Concatenate",
            category="suaveplan",
            description="Join the connected strings with the separator. Empty strings are left out.",
            inputs=[
                io.Autogrow.Input("inputs", template=strings),
                io.String.Input("separator", default=", "),
            ],
            outputs=[io.String.Output(display_name="string")],
        )

    @classmethod
    def execute(cls, inputs: dict, separator: str):
        return io.NodeOutput(separator.join(text for text in inputs.values() if text))
