"""Run the portal under waitress: ``python3 -m pihpc_portal [--config PATH]``."""

import argparse
import logging
import os
import sys


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python3 -m pihpc_portal", description="PiHPC web portal")
    ap.add_argument("--config", help="portal.ini (default /etc/pihpc/portal.ini or $PIHPC_PORTAL_CONFIG)")
    ap.add_argument("--listen", help="override listen address")
    ap.add_argument("--port", type=int, help="override port")
    args = ap.parse_args(argv)
    if args.config:
        os.environ["PIHPC_PORTAL_CONFIG"] = args.config

    logging.basicConfig(level=logging.INFO, stream=sys.stderr,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    from waitress import serve

    from . import create_app
    from .config import Config

    cfg = Config(args.config)
    app = create_app(cfg)
    listen = args.listen or cfg.get("listen")
    port = args.port or cfg.getint("port")
    logging.getLogger("pihpc_portal").info("listening on %s:%d", listen, port)
    # trusted_proxy handling is done by werkzeug's ProxyFix in create_app.
    serve(app, host=listen, port=port, threads=cfg.getint("threads"),
          ident="pihpc_portal", clear_untrusted_proxy_headers=False,
          connection_limit=100, channel_timeout=60)


if __name__ == "__main__":
    main()
