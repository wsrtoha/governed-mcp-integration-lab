"""Command line: python3 -B -m mcp_lab server [--profile P] | demo [--output NEW_DIR]"""

import sys

USAGE = ("usage: python3 -B -m mcp_lab server [--profile normal|restricted|review]\n"
         "       python3 -B -m mcp_lab demo [--output NEW_DIRECTORY]\n")


def main(argv):
    if argv[:1] == ["server"]:
        from .server import main as server_main
        return server_main(argv[1:])
    if argv[:1] == ["demo"]:
        from .demo import main as demo_main
        return demo_main(argv[1:])
    sys.stderr.write(USAGE)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
