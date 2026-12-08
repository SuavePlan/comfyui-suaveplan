import json
import re
from collections.abc import Mapping

BRACED = re.compile(r"\{\{([^{}]*)\}\}")


def named(inputs: dict, names: str) -> dict:
    """The connected values under their variable names. names is the JSON the browser sends, by input slot."""
    names = json.loads(names) if names else {}
    return {names.get(slot, slot): value for slot, value in inputs.items()}


def substitute(text: str, variables: Mapping) -> str:
    """Fill in {{a.b.c}}. Anything that isn't found, or isn't text or a number, stays as written."""
    def replace(match):
        value = variables
        for part in match.group(1).split("."):
            part = part.strip()
            if not isinstance(value, Mapping) or part not in value:
                return match.group(0)
            value = value[part]
        if not isinstance(value, (str, int, float)):  # bool is an int
            return match.group(0)
        return str(value)

    return BRACED.sub(replace, text)
