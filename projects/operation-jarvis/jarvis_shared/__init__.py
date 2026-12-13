"""Shared Python support for JARVIS services.

- ``jarvis_shared.env``: repository ``.env`` parsing, typed env getters, logging.
- ``jarvis_shared.pi_rpc``: persistent Pi RPC sessions for local services.

Entry points add ``projects/operation-jarvis`` to ``sys.path`` and import
``from jarvis_shared import env`` / ``pi_rpc``. Keep this package stdlib-only
apart from ``pi_rpc``'s own imports; importing it must not perform I/O.
"""
