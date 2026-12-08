from comfy_api.latest import io


class SuaveplanRandomLine(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="SuaveplanRandomLine",
            display_name="SuavePlan Random Line",
            category="suaveplan",
            description="Pick one line of the text by the seed.",
            inputs=[
                io.String.Input("text", multiline=True, dynamic_prompts=False, default="",
                                tooltip="One choice per line. Empty lines and lines of spaces are left out."),
                # below zero so "decrement" carries on past 0 and wraps to the last line
                io.Int.Input("seed", default=0, min=-0xffffffff, max=0xffffffffffffffff, control_after_generate=True,
                             tooltip="Counts through the lines, wrapping around."),
            ],
            outputs=[io.String.Output(display_name="line")],
        )

    @classmethod
    def execute(cls, text: str, seed: int):
        lines = [line for line in text.splitlines() if line.strip()]
        return io.NodeOutput(lines[seed % len(lines)] if lines else "")
