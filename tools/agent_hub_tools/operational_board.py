#!/usr/bin/env python3
"""Read-only Agent Hub board entry for the existing hot-loaded tool UI."""
import json
import sys

from continuous_coordinator import Coordinator, default_state_dir, diagnostic


def main():
    try:
        if len(sys.argv) != 3 or sys.argv[1] != "--json" or json.loads(sys.argv[2]) != {}:
            result = diagnostic("BOARD_ARGUMENTS_INVALID", expected="empty arguments object",
                                action="READ_ONLY_NO_CHANGE")
        else:
            result = Coordinator(default_state_dir(), read_only=True).board()
    except (TypeError, ValueError):
        result = diagnostic("BOARD_ARGUMENTS_INVALID", expected="empty arguments object",
                            action="READ_ONLY_NO_CHANGE")
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
