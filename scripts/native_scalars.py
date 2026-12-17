"""Scalar-only validation view of pulumi-yaml v1.12.0 / go-yaml v3.

Native YAMLScalar decodes bool/numbers/null, and otherwise uses node.Value as
string (including timestamps). This does not evaluate expressions or emit YAML.
Reference: pulumi/pulumi-yaml v1.12.0, pkg/pulumiyaml/syntax/encoding/yaml.go
(YAMLScalar), and go-yaml/yaml v3.0.1 resolve.go. Keep UniqueLoader's
alias/duplicate-key rejection; do not use YAML 1.1 coercion. Explicit scalar
tags other than !!str are deliberately unsupported, even when valid natively.
"""
import math
import re
import yaml

from deployment import SupportedTagLoader


class NativeLoader(SupportedTagLoader):
    yaml_implicit_resolvers = {}
    bool_values = {'true': True, 'false': False}


def number(value):
    text = value.replace('_', '')
    special = text.lower()
    if special in ('.nan', '.inf', '+.inf', '-.inf'):
        return math.nan if special == '.nan' else (-math.inf if special[0] == '-' else math.inf)
    unsigned = text.lstrip('+-')
    base = 10
    if unsigned.lower().startswith(('0b', '0o', '0x')):
        base = {'b': 2, 'o': 8, 'x': 16}[unsigned[1].lower()]
    elif len(unsigned) > 1 and unsigned[0] == '0':
        base = 8
    try:
        result = int(text, base)
        if -(2 ** 63) <= result <= 2 ** 63 - 1 or (not text.startswith(('+', '-')) and 0 <= result <= 2 ** 64 - 1):
            return result
    except ValueError:
        pass
    # go-yaml falls back to float for e.g. 08 and integer overflow.
    if re.fullmatch(r'[-+]?(?:\.[0-9]+|[0-9]+(?:\.[0-9]*)?)(?:[eE][-+]?[0-9]+)?', text):
        result = float(text)
        if math.isfinite(result):
            return result
    return value


def numeric(loader, node):
    return number(node.value)


NativeLoader.add_implicit_resolver('tag:yaml.org,2002:bool',
                                 re.compile(r'^(?:true|True|TRUE|false|False|FALSE)$'), list('tTfF'))
NativeLoader.add_implicit_resolver('tag:yaml.org,2002:null',
                                 re.compile(r'^(?:~|null|Null|NULL|)$'), ['~', 'n', 'N', ''])
NativeLoader.add_implicit_resolver('!native-number', re.compile(
    r'^(?:[-+]?(?:[0-9][0-9_]*(?:\.[0-9_]*)?|\.[0-9_]+)(?:[eE][-+]?[0-9_]+)?'
    r'|[-+]?0[bB][01_]+|[-+]?0[oO][0-7_]+|[-+]?0[xX][0-9a-fA-F_]+'
    r'|[-+]?\.(?:inf|Inf|INF)|\.(?:nan|NaN|NAN))$'), list('-+0123456789.'))
NativeLoader.add_constructor('tag:yaml.org,2002:bool', yaml.SafeLoader.construct_yaml_bool)
NativeLoader.add_constructor('tag:yaml.org,2002:null', yaml.SafeLoader.construct_yaml_null)
NativeLoader.add_constructor('!native-number', numeric)


def load_native(source):
    return yaml.load(source, Loader=NativeLoader)
