import json

import nodes
from comfy_api.latest import io

LoraStack = io.Custom("SUAVEPLAN_LORA_STACK")


class SuaveplanLoraStack(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="SuaveplanLoraStack",
            display_name="SuavePlan Lora Stack",
            category="suaveplan",
            description="A list of LoRAs with a strength each. Connect a stack to add to it.",
            inputs=[
                # [{"lora": name, "strength": number}], kept up to date by web/lora.js from the rows on the node
                io.String.Input("loras", default="[]", socketless=True),
                LoraStack.Input("lora_stack", optional=True, tooltip="A stack to add this node's LoRAs to."),
            ],
            outputs=[LoraStack.Output(display_name="lora_stack")],
        )

    @classmethod
    def execute(cls, loras: str, lora_stack: list | None = None):
        rows = [(row["lora"], row["strength"]) for row in json.loads(loras)]
        return io.NodeOutput([*(lora_stack or []), *rows])


class SuaveplanLoraApply(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        stacks = io.Autogrow.TemplatePrefix(LoraStack.Input("lora_stack"), prefix="lora_stack", min=0, max=100)
        return io.Schema(
            node_id="SuaveplanLoraApply",
            display_name="SuavePlan Lora Apply",
            category="suaveplan",
            description="Apply one of the connected lora stacks to the model, chosen by the seed.",
            inputs=[
                io.Model.Input("model"),
                io.Boolean.Input("lora_stack_enabled", default=True),
                # below zero so "decrement" carries on past 0 and wraps to the last stack
                io.Int.Input("seed", default=0, min=-0xffffffff, max=0xffffffffffffffff, control_after_generate=True,
                             tooltip="Counts through the connected stacks from the top, wrapping around."),
                io.Autogrow.Input("stacks", template=stacks),
            ],
            outputs=[
                io.Model.Output(display_name="model"),
                io.Boolean.Output(display_name="enabled", tooltip="On when a stack was applied to the model."),
            ],
        )

    @classmethod
    def execute(cls, model, lora_stack_enabled: bool, seed: int, stacks: dict):
        if not lora_stack_enabled or not stacks:
            return io.NodeOutput(model, False)
        for lora_name, strength in list(stacks.values())[seed % len(stacks)]:
            model = nodes.LoraLoaderModelOnly().load_lora_model_only(model, lora_name, strength)[0]
        return io.NodeOutput(model, True)
