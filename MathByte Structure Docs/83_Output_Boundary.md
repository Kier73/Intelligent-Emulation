# Output Boundary (human-readable surface)

## 1. Mathematical Formula
The output boundary is the projection $\Omega$ that maps internal structural coordinates to human-consumable representations:
$$\Omega: G \to \mathcal{H}$$

where $\mathcal{H}$ is the space of human-readable outputs (text, pixels, audio). $\Omega$ is **lossy** -- it discards structural information not expressible in human-bandwidth channels.

The boundary is only crossed when explicitly required by the goal geodesic $G_*$:
$$\Omega(G) \text{ is called iff } G_* \text{ contains a human-visible relation}$$

Human output bandwidth is the bottleneck: approximately 40 bits/second for reading text. The internal navigation cycle operates at compute speed.

## 2. Notation
- $\Omega$: Output boundary projection operator.
- $\mathcal{H}$: Human-readable output space.
- $G$: Internal geodesic (structural representation).
- Human bandwidth: ~40 bits/s (reading), ~10 bits/s (speaking).
- Internal bandwidth: constrained only by compute and memory throughput.

## 3. Python Syntax Expression
```python
from enum import Enum
from typing import Any

class OutputFormat(Enum):
    TEXT    = 'text'
    JSON    = 'json'
    BINARY  = 'binary'
    NONE    = 'none'

class OutputBoundary:
    def __init__(self, fd_out: int = 1):
        self.fd_out = fd_out
        self._buffer: list[bytes] = []

    def render(self, result: Any, fmt: OutputFormat = OutputFormat.TEXT) -> bytes:
        if fmt == OutputFormat.NONE:
            return b''
        if fmt == OutputFormat.TEXT:
            return str(result).encode('utf-8') + b'\n'
        if fmt == OutputFormat.JSON:
            import json
            return json.dumps(result, default=str).encode('utf-8') + b'\n'
        if fmt == OutputFormat.BINARY:
            return result if isinstance(result, bytes) else bytes([result])
        return b''

    def emit(self, result: Any, fmt: OutputFormat = OutputFormat.TEXT) -> int:
        data = self.render(result, fmt)
        if data:
            return _fd_write(self.fd_out, data)
        return 0

    def buffer(self, result: Any, fmt: OutputFormat = OutputFormat.TEXT) -> None:
        self._buffer.append(self.render(result, fmt))

    def flush(self) -> int:
        combined = b''.join(self._buffer)
        self._buffer.clear()
        return _fd_write(self.fd_out, combined)
```

## 4. WebAssembly (WAT) Expression
```wat
(import "env" "render_result"
  (func $render_result
    (param $result_ptr i32) (param $result_len i32)
    (param $format i32)
    (param $out_ptr i32)
    (result i32)
  )
)

(func $emit_output (param $result_ptr i32) (param $result_len i32)
                   (param $format i32) (result i32)
  (local $rendered_len i32)
  local.get $result_ptr
  local.get $result_len
  local.get $format
  i32.const 0x600
  call $render_result
  local.tee $rendered_len
  i32.const 1
  i32.const 0x600
  local.get $rendered_len
  call $simple_write
  drop
  local.get $rendered_len
)
```

## 5. Codonic Expression
**Chain**: `bd · wr` (16 bits)

**Explanation**:
`bd` (Boundary) is the projection codon -- it transforms a structural geodesic coordinate into the human-readable domain. `wr` emits the result to the output file descriptor (stdout by default, fd=1). The boundary codon is intentionally rare in well-designed agent operation: most of the navigation cycle never crosses it. When the goal geodesic contains no human-visible relation, `bd` is never called. Stdout (fd=1) is the only VL address where the manifold and the human world share a coordinate.
