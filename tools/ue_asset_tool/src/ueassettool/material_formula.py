"""Readable shader formulas from a decoded material contract.

The material contract stores the exact editor expression graph (nodes,
inputs, links).  This module walks it from the material outputs (or from
MaterialFunction outputs) and prints HLSL-like statements, so a reader can
see e.g. ``Opacity = lerp($ShallowOpacity, $DeepOpacity, saturate(...))``.

It is a *description* of the serialized graph, not the UE HLSL translator:
unknown expression classes are printed generically as
``ClassName(slot=value, ...)`` instead of being guessed.  Custom-node HLSL
bodies are returned verbatim in ``custom_code``.
"""

from __future__ import annotations

import sys
from typing import Any

SCHEMA = "ueassettool.material-formula/v1"

_BINARY = {"Add": "+", "Subtract": "-", "Multiply": "*", "Divide": "/"}

# Short class -> (printed function, ordered input slots).
_CALLS: dict[str, tuple[str, tuple[str, ...]]] = {
    "LinearInterpolate": ("lerp", ("A", "B", "Alpha")),
    "Clamp": ("clamp", ("Input", "Min", "Max")),
    "Saturate": ("saturate", ("Input",)),
    "Abs": ("abs", ("Input",)),
    "Floor": ("floor", ("Input",)),
    "Ceil": ("ceil", ("Input",)),
    "Frac": ("frac", ("Input",)),
    "Round": ("round", ("Input",)),
    "Sign": ("sign", ("Input",)),
    "SquareRoot": ("sqrt", ("Input",)),
    "Length": ("length", ("Input",)),
    "Normalize": ("normalize", ("VectorInput",)),
    "Exponential": ("exp", ("Input",)),
    "Exponential2": ("exp2", ("Input",)),
    "Logarithm": ("log", ("X",)),
    "Logarithm2": ("log2", ("X",)),
    "Logarithm10": ("log10", ("X",)),
    "Power": ("pow", ("Base", "Exponent")),
    "Max": ("max", ("A", "B")),
    "Min": ("min", ("A", "B")),
    "Fmod": ("fmod", ("A", "B")),
    "Step": ("step", ("Y", "X")),
    "SmoothStep": ("smoothstep", ("Min", "Max", "Value")),
    "DotProduct": ("dot", ("A", "B")),
    "CrossProduct": ("cross", ("A", "B")),
    "Distance": ("distance", ("A", "B")),
    "AppendVector": ("append", ("A", "B")),
    "DDX": ("ddx", ("Value",)),
    "DDY": ("ddy", ("Value",)),
    "Arctangent2": ("atan2", ("Y", "X")),
    "Arctangent2Fast": ("atan2", ("Y", "X")),
    "Sine": ("sin", ("Input",)),
    "Cosine": ("cos", ("Input",)),
    "Tangent": ("tan", ("Input",)),
    "If": ("if_cmp", ("A", "B", "AGreaterThanB", "AEqualsB", "ALessThanB")),
}

# UE does not serialize properties equal to the class default, so an
# unconnected input whose Const* attribute is absent uses these constructor
# defaults (UMaterialExpression* constructors, UE 5.x).
_DEFAULTS: dict[tuple[str, str], float] = {
    ("Add", "A"): 0.0, ("Add", "B"): 1.0,
    ("Subtract", "A"): 1.0, ("Subtract", "B"): 1.0,
    ("Multiply", "A"): 0.0, ("Multiply", "B"): 1.0,
    ("Divide", "A"): 1.0, ("Divide", "B"): 2.0,
    ("LinearInterpolate", "A"): 0.0, ("LinearInterpolate", "B"): 1.0, ("LinearInterpolate", "Alpha"): 0.5,
    ("Clamp", "Min"): 0.0, ("Clamp", "Max"): 1.0,
    ("Power", "Exponent"): 2.0,
    ("Max", "A"): 0.0, ("Max", "B"): 1.0, ("Min", "A"): 0.0, ("Min", "B"): 1.0,
    ("Step", "Y"): 0.0, ("Step", "X"): 1.0,
    ("SmoothStep", "Min"): 0.0, ("SmoothStep", "Max"): 1.0, ("SmoothStep", "Value"): 0.0,
}

_LEAVES = {
    "Time": "Time", "WorldPosition": "WorldPosition", "PixelDepth": "PixelDepth",
    "CameraPositionWS": "CameraPosition", "ObjectPositionWS": "ObjectPosition",
    "VertexNormalWS": "VertexNormalWS", "PixelNormalWS": "PixelNormalWS",
    "CameraVectorWS": "CameraVector", "ScreenPosition": "ScreenPosition",
    "VertexColor": "VertexColor", "ActorPositionWS": "ActorPosition",
    "ObjectRadius": "ObjectRadius", "DeltaTime": "DeltaTime", "Pi": "PI",
    "ViewSize": "ViewSize", "TwoSidedSign": "TwoSidedSign",
}

# UE TextureSample-like output pins: RGB, R, G, B, A, RGBA.
_TEXTURE_OUTPUTS = (".rgb", ".r", ".g", ".b", ".a", "")

_SKIP_ATTRS = {
    "MaterialExpressionEditorX", "MaterialExpressionEditorY", "MaterialExpressionGuid",
    "ExpressionGUID", "Desc", "Material", "Function", "bCollapsed", "Outputs",
    "bRealtimePreview", "bNeedToUpdatePreview", "bShowOutputNameOnPin", "bHidePreviewWindow",
    "SortPriority", "Group", "bShowOutputs", "ParameterName",
}


def _short(class_name: Any) -> str:
    text = str(class_name or "")
    return text[len("MaterialExpression"):] if text.startswith("MaterialExpression") else text


def _leaf_name(reference: Any) -> str | None:
    if isinstance(reference, dict) and isinstance(reference.get("object"), str):
        return reference["object"].rsplit("/", 1)[-1].split(".")[-1].split(":")[-1]
    return None


def format_value(value: Any) -> str:
    """Compact text for a decoded attribute value (float, color, vector, ref)."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        return f"{value:.6g}"
    if isinstance(value, (int, str)):
        return str(value)
    if isinstance(value, list):
        return "(" + ", ".join(format_value(item) for item in value) + ")"
    if isinstance(value, dict):
        name = _leaf_name(value)
        if name and "package_index" in value:
            return name
        if isinstance(value.get("fields"), dict):
            return format_value(value["fields"])
        lowered = {str(key).lower(): item for key, item in value.items()}
        for axes in (("r", "g", "b", "a"), ("x", "y", "z", "w")):
            present = [lowered[axis] for axis in axes if axis in lowered]
            if len(present) >= 2 and all(isinstance(item, (int, float)) for item in present):
                return f"float{len(present)}(" + ", ".join(format_value(item) for item in present) + ")"
        if "value" in value and len(value) <= 3:
            return format_value(value["value"])
        return "{" + ", ".join(f"{key}: {format_value(item)}" for key, item in value.items()) + "}"
    return "null" if value is None else str(value)


def _items(value: Any) -> list[dict[str, Any]]:
    if isinstance(value, dict) and isinstance(value.get("items"), list):
        return [item.get("fields", item) if isinstance(item, dict) else {} for item in value["items"]]
    return []


def _swizzle(mask: Any) -> str:
    if not isinstance(mask, dict) or not mask.get("enabled"):
        return ""
    channels = "".join(axis for axis in "rgba" if mask.get(axis))
    return f".{channels}" if channels else ""


class _Printer:
    def __init__(self, contract: dict[str, Any], *, inline_depth: int):
        graph = contract.get("graph") or {}
        self.nodes = {node["object"]: node for node in graph.get("nodes", []) if node.get("object")}
        self.inline_depth = inline_depth
        self.temps: dict[str, str] = {}
        self.statements: list[dict[str, str]] = []
        self.parameters: dict[str, dict[str, Any]] = {}
        self.textures: dict[str, str] = {}
        self.functions: dict[str, int] = {}
        self.custom: dict[str, dict[str, Any]] = {}
        self.uses: dict[str, int] = {}
        self.visiting: set[str] = set()

    # -- graph helpers -------------------------------------------------
    def _connected(self, node: dict[str, Any]) -> list[dict[str, Any]]:
        return [item for item in node.get("inputs", []) if item.get("connected")]

    def count_uses(self, roots: list[dict[str, Any]]) -> None:
        stack = [item["expression"]["object"] for item in roots]
        seen: set[str] = set()
        for obj in stack:
            self.uses[obj] = self.uses.get(obj, 0) + 1
        while stack:
            obj = stack.pop()
            if obj in seen or obj not in self.nodes:
                continue
            seen.add(obj)
            for item in self._connected(self.nodes[obj]):
                child = item["expression"]["object"]
                self.uses[child] = self.uses.get(child, 0) + 1
                stack.append(child)

    def _input_map(self, node: dict[str, Any]) -> dict[str, dict[str, Any]]:
        return {str(item.get("slot")): item for item in node.get("inputs", [])}

    def _slot(self, node: dict[str, Any], slot: str, depth: int, default: Any = None) -> str:
        item = self._input_map(node).get(slot)
        if item and item.get("connected"):
            return self.reference(item, depth + 1)
        attrs = node.get("attributes", {})
        for key in (f"Const{slot}", f"{slot}Default", f"Default{slot}", f"Const{slot}Value"):
            if key in attrs:
                return format_value(attrs[key])
        class_default = _DEFAULTS.get((_short(node.get("class")), slot))
        if class_default is not None:
            return format_value(class_default)
        return format_value(default) if default is not None else f"<{slot}?>"

    # -- printing ------------------------------------------------------
    def reference(self, item: dict[str, Any], depth: int) -> str:
        obj = item["expression"]["object"]
        node = self.nodes.get(obj)
        output_index = int(item.get("output_index") or 0)
        suffix = _swizzle(item.get("mask"))
        if node is None:
            return f"<missing {obj}>{suffix}"
        base = self.expression(node, depth)
        short = _short(node.get("class"))
        if "TextureSample" in short and not suffix and 0 <= output_index < len(_TEXTURE_OUTPUTS):
            suffix = _TEXTURE_OUTPUTS[output_index]
        elif short == "MaterialFunctionCall":
            suffix = "." + self._function_output_name(node, output_index) + suffix
        elif output_index and not suffix:
            suffix = f".out{output_index}"
        return base + suffix

    def _function_output_name(self, node: dict[str, Any], index: int) -> str:
        attrs = node.get("attributes", {})
        outputs = _items(attrs.get("FunctionOutputs")) or _items(attrs.get("Outputs"))
        if 0 <= index < len(outputs):
            entry = outputs[index]
            output = entry.get("Output")
            name = None
            if isinstance(output, dict):
                name = (output.get("fields") or output).get("OutputName")
            name = name or entry.get("OutputName")
            if isinstance(name, str) and name and name != "None":
                return name
        return f"out{index}"

    def expression(self, node: dict[str, Any], depth: int) -> str:
        obj = node["object"]
        if obj in self.temps:
            return self.temps[obj]
        if obj in self.visiting:
            return f"<cycle {node.get('name')}>"
        short = _short(node.get("class"))
        leaf = self._leaf(node, short)
        if leaf is not None:
            return leaf
        self.visiting.add(obj)
        try:
            text = self._compose(node, short, depth)
        finally:
            self.visiting.discard(obj)
        if short in ("Reroute", "NamedRerouteDeclaration"):
            return text
        if self.uses.get(obj, 0) > 1 or depth >= self.inline_depth:
            name = f"t{len(self.temps)}_{short}"
            self.temps[obj] = name
            self.statements.append({"name": name, "expr": text, "node": str(node.get("name"))})
            return name
        return text

    def _leaf(self, node: dict[str, Any], short: str) -> str | None:
        attrs = node.get("attributes", {})
        if short == "Constant":
            return format_value(attrs.get("R", 0.0))
        if short == "Constant2Vector":
            return f"float2({format_value(attrs.get('R', 0.0))}, {format_value(attrs.get('G', 0.0))})"
        if short in ("Constant3Vector", "Constant4Vector"):
            return format_value(attrs.get("Constant", {}))
        if short in _LEAVES:
            return _LEAVES[short]
        if short in ("ScalarParameter", "VectorParameter", "StaticBoolParameter", "DoubleVectorParameter"):
            name = str(attrs.get("ParameterName") or node.get("name"))
            self.parameters[name] = {"class": short, "default": attrs.get("DefaultValue"),
                                     "group": attrs.get("Group")}
            return f"${name}"
        if short == "CollectionParameter":
            collection = _leaf_name(attrs.get("Collection")) or "MPC"
            return f"{collection}.{attrs.get('ParameterName')}"
        if short == "FunctionInput":
            return f"in.{attrs.get('InputName') or node.get('name')}"
        if short == "TextureCoordinate":
            index = attrs.get("CoordinateIndex", 0)
            u, v = attrs.get("UTiling", 1.0), attrs.get("VTiling", 1.0)
            text = f"UV{index}"
            if (u, v) != (1.0, 1.0):
                text += f"*float2({format_value(u)}, {format_value(v)})"
            return text
        if short in ("TextureObject", "TextureObjectParameter"):
            return self._texture_name(node, attrs)
        return None

    def _texture_name(self, node: dict[str, Any], attrs: dict[str, Any]) -> str:
        texture = _leaf_name(attrs.get("Texture")) or "none"
        name = attrs.get("ParameterName")
        if name:
            self.parameters[str(name)] = {"class": _short(node.get("class")), "default": texture,
                                          "group": attrs.get("Group")}
            label = f"${name}"
        else:
            label = texture
        self.textures[label] = texture
        return label

    def _compose(self, node: dict[str, Any], short: str, depth: int) -> str:
        attrs = node.get("attributes", {})
        if short in _BINARY:
            return f"({self._slot(node, 'A', depth, 0.0)} {_BINARY[short]} {self._slot(node, 'B', depth, 1.0)})"
        if short == "OneMinus":
            return f"(1 - {self._slot(node, 'Input', depth)})"
        if short in _CALLS:
            name, slots = _CALLS[short]
            args = [self._slot(node, slot, depth) for slot in slots]
            # UE Sine/Cosine: sin(x * 2pi / Period); Period defaults to 1, 0 means radians.
            period = attrs.get("Period", 1.0)
            if short in ("Sine", "Cosine") and period not in (0, 0.0):
                args = [f"{args[0]} * 6.28319" + (f" / {format_value(period)}" if period != 1.0 else "")]
            return f"{name}({', '.join(args)})"
        if short == "ComponentMask":
            channels = "".join(axis.lower() for axis in "RGBA" if attrs.get(axis))
            return f"{self._slot(node, 'Input', depth)}.{channels or 'r'}"
        if short in ("Reroute", "NamedRerouteDeclaration"):
            return self._slot(node, "Input", depth)
        if short == "NamedRerouteUsage":
            target = attrs.get("Declaration")
            declaration = self.nodes.get(target.get("object")) if isinstance(target, dict) else None
            return self.expression(declaration, depth) if declaration else f"<reroute {_leaf_name(target)}>"
        if short == "Panner":
            speed = f"float2({format_value(attrs.get('SpeedX', 0.0))}, {format_value(attrs.get('SpeedY', 0.0))})"
            speed_text = self._slot(node, "Speed", depth, None) if "Speed" in self._input_map(node) and self._input_map(node)["Speed"].get("connected") else speed
            return f"pan({self._slot(node, 'Coordinate', depth, 'UV0')}, {self._slot(node, 'Time', depth, 'Time')}, {speed_text})"
        if "TextureSample" in short:
            label = self._texture_name(node, attrs)
            inputs = self._input_map(node)
            if inputs.get("TextureObject", {}).get("connected"):
                label = self._slot(node, "TextureObject", depth)
            uv = self._slot(node, "Coordinates", depth, f"UV{attrs.get('ConstCoordinate', 0)}")
            return f"tex({label}, {uv})"
        if short in ("StaticSwitchParameter", "StaticSwitch"):
            name = attrs.get("ParameterName")
            if name:
                self.parameters[str(name)] = {"class": short, "default": attrs.get("DefaultValue"),
                                              "group": attrs.get("Group")}
            condition = f"${name}" if name else self._slot(node, "Value", depth, attrs.get("DefaultValue"))
            return f"({condition} ? {self._slot(node, 'A', depth)} : {self._slot(node, 'B', depth)})"
        if short == "MaterialFunctionCall":
            function = _leaf_name(attrs.get("MaterialFunction")) or "<function?>"
            self.functions[function] = self.functions.get(function, 0) + 1
            args = []
            for item in node.get("inputs", []):
                if item.get("connected"):
                    label = item.get("serialized_input_name") or item.get("slot")
                    args.append(f"{label}={self.reference(item, depth + 1)}")
            return f"{function}({', '.join(args)})"
        if short == "Custom":
            label = str(attrs.get("Description") or node.get("name"))
            names = [str(entry.get("InputName")) for entry in _items(attrs.get("Inputs"))]
            args = []
            for index, input_name in enumerate(names):
                args.append(f"{input_name}={self._slot(node, f'Inputs[{index}].Input', depth)}")
            self.custom[label] = {
                "node": node.get("name"), "output_type": attrs.get("OutputType"),
                "inputs": names, "code": attrs.get("Code"),
                "additional_outputs": [entry.get("OutputName") for entry in _items(attrs.get("AdditionalOutputs"))],
            }
            return f"custom:{label}({', '.join(args)})"
        return self._generic(node, short, depth)

    def _generic(self, node: dict[str, Any], short: str, depth: int) -> str:
        attrs = node.get("attributes", {})
        parts = []
        for item in node.get("inputs", []):
            if item.get("connected"):
                label = item.get("serialized_input_name") or item.get("slot")
                parts.append(f"{label}={self.reference(item, depth + 1)}")
        for key, value in attrs.items():
            if key in _SKIP_ATTRS or isinstance(value, dict) and value.get("kind") in ("expression_input", "material_input"):
                continue
            if isinstance(value, (bool, int, float, str)):
                parts.append(f"{key}={format_value(value)}")
        return f"{short}({', '.join(parts)})"


def _function_output_roots(contract: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    roots = []
    for node in (contract.get("graph") or {}).get("nodes", []):
        if node.get("class") != "MaterialExpressionFunctionOutput":
            continue
        name = node.get("attributes", {}).get("OutputName") or node.get("name")
        for item in node.get("inputs", []):
            if item.get("connected"):
                roots.append((f"out.{name}", item))
    return roots


def material_formulas(contract: dict[str, Any], *, inline_depth: int = 6) -> dict[str, Any]:
    """Return statements/outputs/parameters for one material contract."""
    # Long expression chains recurse once per node; large water materials
    # exceed the default limit of 1000 Python frames.
    sys.setrecursionlimit(max(sys.getrecursionlimit(), 20000))
    graph = contract.get("graph") or {}
    roots: list[tuple[str, dict[str, Any]]] = [
        (str(item.get("slot")), item)
        for item in graph.get("material_outputs", [])
        if item.get("connected")
    ]
    roots += _function_output_roots(contract)
    printer = _Printer(contract, inline_depth=inline_depth)
    printer.count_uses([item for _name, item in roots])
    outputs = [{"output": name, "expr": printer.reference(item, 0)} for name, item in roots]
    return {
        "schema": SCHEMA,
        "status": "DESCRIBED" if outputs else "NO_CONNECTED_OUTPUTS",
        "outputs": outputs,
        "statements": printer.statements,
        "parameters": printer.parameters,
        "textures": printer.textures,
        "function_calls": printer.functions,
        "custom_code": printer.custom,
        "semantics": "Readable description of the serialized editor graph; not the UE HLSL translator.",
    }


def formulas_text(result: dict[str, Any]) -> str:
    lines = [f"{item['name']} = {item['expr']}" for item in result.get("statements", [])]
    lines += [f"{item['output']} = {item['expr']}" for item in result.get("outputs", [])]
    return "\n".join(lines)
