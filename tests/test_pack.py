import asyncio
import importlib.util
import sys
import types
import unittest

from aiohttp import web

from load_pack import PACK


class PackTest(unittest.TestCase):
    def test_loads_like_comfyui(self):
        spec = importlib.util.spec_from_file_location("suaveplan_loaded", PACK / "__init__.py",
                                                      submodule_search_locations=[str(PACK)])
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        # the real server module takes half a minute to import; only its route table is needed
        server = types.ModuleType("server")
        routes = web.RouteTableDef()
        server.PromptServer = types.SimpleNamespace(instance=types.SimpleNamespace(routes=routes))
        sys.modules["server"] = server
        self.addCleanup(sys.modules.pop, "server")
        spec.loader.exec_module(module)
        extension = asyncio.run(module.comfy_entrypoint())
        asyncio.run(extension.on_load())
        nodes = {node.GET_SCHEMA().node_id: node for node in asyncio.run(extension.get_node_list())}

        self.assertEqual(module.WEB_DIRECTORY, "./web")
        self.assertEqual({name: node.GET_SCHEMA().display_name for name, node in nodes.items()}, {
            "SuaveplanAspectRatio": "SuavePlan Any Aspect Ratio",
            "SuaveplanConcatenate": "SuavePlan Concatenate",
            "SuaveplanDebug": "SuavePlan Debug",
            "SuaveplanLoadImage": "SuavePlan Load Image",
            "SuaveplanLocale": "SuavePlan Locale",
            "SuaveplanLuminanceDifference": "SuavePlan Luminance Difference",
            "SuaveplanLoraApply": "SuavePlan Lora Apply",
            "SuaveplanLoraStack": "SuavePlan Lora Stack",
            "SuaveplanMaskImageColor": "SuavePlan Mask Image Color",
            "SuaveplanPrompt": "SuavePlan Prompt",
            "SuaveplanRandomLine": "SuavePlan Random Line",
            "SuaveplanSaveImage": "SuavePlan Save Image",
        })
        self.assertEqual(sorted({route.path for route in routes}),
                         [f"/suaveplan/{path}" for path in ("folder", "folder/browse", "folder/cancel", "folder/settings",
                                                            "gallery", "gallery/picture", "gallery/thumb", "gallery/workflow", "key",
                                                            "keys", "keys/clear", "keys/generate", "lock", "lock_after", "picture",
                                                            "unlock", "workflow")])
        self.assertEqual(nodes["SuaveplanPrompt"].RETURN_NAMES, ["prompt", "pipe"])
        self.assertEqual(nodes["SuaveplanLocale"].RETURN_NAMES, ["pipe", "continent", "country", "nationality"])

        options = nodes["SuaveplanLocale"].INPUT_TYPES()["required"]["continent"][1]["options"]
        self.assertEqual([o["key"] for o in options],
                         ["all", "Africa", "Antarctica", "Asia", "Europe", "North America", "Oceania", "South America"])
        for option in options:
            self.assertEqual(option["inputs"]["required"]["country"][1]["options"][0], "all")
