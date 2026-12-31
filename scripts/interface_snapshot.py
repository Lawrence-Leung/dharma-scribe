"""List the public command grammar, excluding help text and software version."""
import argparse
import json
from pathlib import Path
from dharma_scribe.cli import build_parser


def snapshot(parser=None):
    parser = parser or build_parser()
    result = {}
    def walk(cmd, path):
        args = []
        result[path] = args
        for a in cmd._actions:
            if isinstance(a, argparse._SubParsersAction):
                for name, child in sorted(a.choices.items()):
                    walk(child, (path+" "+name).strip())
            elif a.dest not in ("help", "version"):
                args.append([a.dest, a.option_strings, bool(a.required), a.nargs,
                             list(a.choices) if a.choices else None,
                             getattr(a.type, "__name__", None), a.default])
    walk(parser, "")
    return result


if __name__ == "__main__":
    print(json.dumps(snapshot(), ensure_ascii=False, indent=2))
