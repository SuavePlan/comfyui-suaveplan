from comfy_api.latest import io

from ..prompt.prompt_node import SuaveplanPipe
from .countries import CONTINENTS, pick_country


def continent_option(continent: str) -> io.DynamicCombo.Option:
    countries = sorted(name for group, names in CONTINENTS.items() if continent in ("all", group) for name in names)
    return io.DynamicCombo.Option(continent, [io.Combo.Input("country", options=["all", *countries], default="all")])


class SuaveplanLocale(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="SuaveplanLocale",
            display_name="SuavePlan Locale",
            category="suaveplan",
            description="Pick a country, or let the seed choose from a continent.",
            inputs=[
                io.DynamicCombo.Input("continent", options=[continent_option(c) for c in ("all", *CONTINENTS)]),
                # below zero so "decrement" carries on past 0 and wraps to the last country
                io.Int.Input("seed", default=0, min=-0xffffffff, max=0xffffffffffffffff, control_after_generate=True,
                             tooltip="Used when country is all: counts through the countries, wrapping around."),
            ],
            outputs=[
                SuaveplanPipe.Output(display_name="pipe"),
                io.String.Output(display_name="continent"),
                io.String.Output(display_name="country"),
                io.String.Output(display_name="nationality"),
            ],
        )

    @classmethod
    def execute(cls, continent: dict, seed: int):
        group, country, nationality = pick_country(continent["continent"], continent["country"], seed)
        locale = {"continent": group, "country": country, "nationality": nationality}
        return io.NodeOutput(locale, group, country, nationality)
