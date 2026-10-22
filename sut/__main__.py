"""Lance RésaLocale : python -m sut --port 5000 --db resalocale.db"""
import argparse
import logging

from .app import create_app
from .defects import FIXED


def main():
    parser = argparse.ArgumentParser(description="RésaLocale (application testée)")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=5000)
    parser.add_argument("--db", default="resalocale.db")
    args = parser.parse_args()
    logging.getLogger("werkzeug").setLevel(logging.WARNING)
    print(f"RésaLocale sur http://{args.host}:{args.port} (base {args.db}, correctifs: "
          f"{','.join(sorted(FIXED)) or 'aucun'})", flush=True)
    create_app(args.db).run(host=args.host, port=args.port, threaded=True)


if __name__ == "__main__":
    main()
