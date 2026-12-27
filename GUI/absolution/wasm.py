"""
WebAssembly, written in Python — the boop engine.

先輩 asked on day one whether you could write wasm in Python. You can:
this module assembles a complete WebAssembly binary BY HAND — magic
number, sections, LEB128 sizes, raw opcodes — no compiler, no toolchain,
no .wat files. The module exports one function:

    s(i: f32, f: f32, sr: f32) -> f32

the i-th audio sample of a TiVo-style boop: a triangle wave at frequency
f with a squared 120ms decay envelope. The browser glue (also generated
here — a few loader lines emitted into the page, never a .js file) fills
an AudioBuffer with it and plays it when you roam the TiVo menu.

Honesty ledger: wasm cannot instantiate itself; the loader below is real
JavaScript, generated from Python at render time. The repo still contains
only .py files and the GitHub language bar still reads 100% Python.
先輩 sanctioned this trade ("wasm is the goat") on 2026-07-11.
"""

import struct

# --- encoding helpers ---------------------------------------------------------------

def _uleb(value):
    """Unsigned LEB128."""
    out = bytearray()
    while True:
        byte = value & 0x7F
        value >>= 7
        if value:
            out.append(byte | 0x80)
        else:
            out.append(byte)
            return bytes(out)


def _section(section_id, payload):
    return bytes([section_id]) + _uleb(len(payload)) + payload


def _vec(items):
    return _uleb(len(items)) + b''.join(items)


# --- opcodes used -------------------------------------------------------------------

_LOCAL_GET = 0x20
_LOCAL_SET = 0x21
_LOCAL_TEE = 0x22
_F32_CONST = 0x43
_F32_ABS = 0x8B
_F32_FLOOR = 0x8E
_F32_SUB = 0x93
_F32_MUL = 0x94
_F32_DIV = 0x95
_F32_MAX = 0x97
_END = 0x0B
_F32 = 0x7D
_FUNC_TYPE = 0x60


def _local(op, index):
    return bytes([op]) + _uleb(index)


def _const(value):
    return bytes([_F32_CONST]) + struct.pack('<f', value)


def build_boop_module(decay_seconds=0.12, gain=0.3):
    """Assemble the boop sampler as a complete .wasm binary.

    Locals: 0=i, 1=f, 2=sr (params); 3=t, 4=frac, 5=env.
    sample = tri(frac(t*f)) * env(t)^2 * gain, tri in [-1, 1].
    """
    body = b''.join([
        # t = i / sr
        _local(_LOCAL_GET, 0), _local(_LOCAL_GET, 2), bytes([_F32_DIV]),
        _local(_LOCAL_SET, 3),
        # frac = t*f - floor(t*f)
        _local(_LOCAL_GET, 3), _local(_LOCAL_GET, 1), bytes([_F32_MUL]),
        _local(_LOCAL_TEE, 4),
        _local(_LOCAL_GET, 4), bytes([_F32_FLOOR]), bytes([_F32_SUB]),
        _local(_LOCAL_SET, 4),
        # env = max(0, 1 - t/decay); env = env*env
        _const(1.0),
        _local(_LOCAL_GET, 3), _const(1.0 / decay_seconds), bytes([_F32_MUL]),
        bytes([_F32_SUB]),
        _const(0.0), bytes([_F32_MAX]),
        _local(_LOCAL_TEE, 5), _local(_LOCAL_GET, 5), bytes([_F32_MUL]),
        _local(_LOCAL_SET, 5),
        # tri = 2*|2*frac - 1| - 1
        _const(2.0), _local(_LOCAL_GET, 4), bytes([_F32_MUL]),
        _const(1.0), bytes([_F32_SUB]),
        bytes([_F32_ABS]),
        _const(2.0), bytes([_F32_MUL]),
        _const(1.0), bytes([_F32_SUB]),
        # out = tri * env^2 * gain
        _local(_LOCAL_GET, 5), bytes([_F32_MUL]),
        _const(gain), bytes([_F32_MUL]),
        bytes([_END]),
    ])

    # one local group: 3 x f32 (locals 3..5)
    locals_decl = _vec([_uleb(3) + bytes([_F32])])
    code_entry = _uleb(len(locals_decl) + len(body)) + locals_decl + body

    type_section = _section(1, _vec([
        bytes([_FUNC_TYPE]) + _vec([bytes([_F32])] * 3) + _vec([bytes([_F32])])
    ]))
    function_section = _section(3, _vec([_uleb(0)]))
    export_section = _section(7, _vec([
        _uleb(1) + b's' + bytes([0x00]) + _uleb(0)  # export "s" = func 0
    ]))
    code_section = _section(10, _vec([code_entry]))

    return (b'\x00asm' + b'\x01\x00\x00\x00'
            + type_section + function_section + export_section + code_section)


# --- the page glue ------------------------------------------------------------------

def boop_glue():
    """Loader emitted into TiVo guide pages: instantiates /boops.wasm and
    plays a boop when the selection roams (hover) or commits (click).
    Browsers gate audio behind a user gesture — the first click arms the
    AudioContext, hover boops flow after that. Generated from Python;
    no .js file exists."""
    return """<script>
(async () => { try {
  const mod = await WebAssembly.instantiateStreaming(fetch('/boops.wasm'));
  const s = mod.instance.exports.s;
  const C = new (window.AudioContext || window.webkitAudioContext)();
  const boop = (freq) => { if (C.state !== 'running') return;
    const sr = C.sampleRate, n = (sr * 0.12) | 0;
    const buf = C.createBuffer(1, n, sr), d = buf.getChannelData(0);
    for (let i = 0; i < n; i++) d[i] = s(i, freq, sr);
    const src = C.createBufferSource();
    src.buffer = buf; src.connect(C.destination); src.start(); };
  document.addEventListener('click', () => C.resume(), { once: true });
  document.querySelectorAll('.tc-item, .g-chan a').forEach(el => {
    el.addEventListener('mouseenter', () => boop(659.25));
    el.addEventListener('click', () => boop(880)); });
} catch (e) {} })();
</script>"""


# The bfcache exorcist: Safari keeps a failed <video>'s compositor layer
# alive across back/forward navigation (the floating black box). A page
# restored from bfcache reloads itself, tearing the zombie layer down.
GHOST_BUSTER = ("<script>window.addEventListener('pageshow',"
                "e=>{if(e.persisted)location.reload()});</script>")
