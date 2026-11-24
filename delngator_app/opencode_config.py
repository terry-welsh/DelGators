"""Edit OpenCode's nesting setting without rewriting JSONC comments or other values."""
import json
import re

from .common import Problem


_STRING = r'"(?:\\.|[^"\\])*"'


def parse_config(content):
    text = content.decode("utf-8-sig")

    def mask_comment(match):
        value = match.group()
        if value.startswith('"'):
            return value
        return "".join(c if c in "\r\n" else " " for c in value)

    masked = re.sub(_STRING + r'|//[^\r\n]*|/\*[\s\S]*?\*/', mask_comment, text)
    masked = re.sub('(' + _STRING + r')|,(?=\s*[}\]])',
                    lambda m: m.group(1) if m.group(1) else " ", masked)

    def unique_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate config key")
            result[key] = value
        return result

    def invalid_constant(_):
        raise ValueError("Invalid JSON constant")

    try:
        data = json.loads(masked, object_pairs_hook=unique_object, parse_constant=invalid_constant)
        if not isinstance(data, dict):
            raise ValueError("Config must be an object")
        experimental = data.get("experimental", {})
        if not isinstance(experimental, dict):
            raise ValueError("experimental must be an object")
        for section in (data, experimental):
            if "subagent_depth" in section:
                depth = section["subagent_depth"]
                if type(depth) is not int or not 0 <= depth <= 9007199254740991:
                    raise ValueError("Invalid subagent_depth")
    except ValueError:
        raise Problem("Invalid or ambiguous OpenCode JSON/JSONC settings. Review the config before setup.", 2) from None
    return text, masked, data


def _member(masked, start, name):
    decoder = json.JSONDecoder()
    cursor = start + 1
    while True:
        cursor = re.compile(r'\s*').match(masked, cursor).end()
        if masked[cursor] == "}":
            return None
        key, cursor = decoder.raw_decode(masked, cursor)
        cursor = re.compile(r'\s*').match(masked, cursor).end() + 1  # colon
        cursor = re.compile(r'\s*').match(masked, cursor).end()
        value_start = cursor
        _, cursor = decoder.raw_decode(masked, cursor)
        if key == name:
            return value_start, cursor
        cursor = re.compile(r'\s*').match(masked, cursor).end()
        if masked[cursor] == ",":
            cursor += 1


def ensure_nesting(content, minimum=2):
    if content is None:
        return (json.dumps({"experimental": {"subagent_depth": minimum}}, indent=2) + "\n").encode()
    text, masked, data = parse_config(content)
    minimum = max(minimum, data.get("subagent_depth", 0))
    depth = data.get("experimental", {}).get("subagent_depth")
    if depth is not None and depth >= minimum:
        return content
    root_start = len(masked) - len(masked.lstrip())
    experimental = _member(masked, root_start, "experimental")
    if depth is not None:
        start, end = _member(masked, experimental[0], "subagent_depth")
        text = text[:start] + str(minimum) + text[end:]
    else:
        newline = "\r\n" if "\r\n" in text else "\n"
        if experimental is None:
            start, fields = root_start, data
            field = '"experimental": {"subagent_depth": ' + str(minimum) + '}'
        else:
            start, fields = experimental[0], data["experimental"]
            field = '"subagent_depth": ' + str(minimum)
        addition = newline + "  " + field + ("," if fields else "") + newline
        text = text[:start + 1] + addition + text[start + 1:]
    prefix = b"\xef\xbb\xbf" if content.startswith(b"\xef\xbb\xbf") else b""
    return prefix + text.encode()
