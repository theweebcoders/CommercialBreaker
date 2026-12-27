"""
Absolution - the CommercialBreaker web interface.

100% Python: every byte of HTML, CSS, SVG — and WebAssembly — this
package serves is generated from Python source. There are no
.html/.css/.js/.svg/.wasm files anywhere in the repo. Live updates use
Netscape-era server push (forever-frame streaming iframes), behavior
comes from forms + server-side state, and animation is CSS-only.

Script-bytes ledger (user-sanctioned 2026-07-11, "wasm is the goat"):
exactly two generated script snippets exist, both emitted from wasm.py —
the wasm boop loader (wasm cannot instantiate itself) and a one-line
bfcache guard that exorcises Safari's zombie video layers. No .js files;
the GitHub language bar reads 100% Python.
"""


def WebServer():
    """Launch the Absolution web interface (blocks until shutdown)."""
    from .server import run
    run()
