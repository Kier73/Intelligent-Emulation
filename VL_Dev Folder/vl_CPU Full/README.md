# VL_CPU Full

`VL_CPU Full` is a standalone 256-bit Virtual Layer CPU package built to sit beside `VL_System` rather than replace it.

It includes:

- a 256-bit instruction word and 256-bit architectural registers
- codonic chain packing plus 256-bit Seed256 navigation receipts
- a byte-addressed memory substrate with a console output lane
- a broad scalar/vector/control/memory instruction family
- explicit combo instructions such as `MEMCPY`, `MEMSET`, and `DOTP64`
- two promoted execution paths: affine countdown-loop navigation and byte-copy loop navigation
- exact instruction recall for stable register-only effects

Files worth starting with:

- [vl_cpu_full/cpu.py](</C:/Users/kross/Downloads/Virtual Layer 1.0/vl_CPU Full/vl_cpu_full/cpu.py>)
- [vl_cpu_full/codonic.py](</C:/Users/kross/Downloads/Virtual Layer 1.0/vl_CPU Full/vl_cpu_full/codonic.py>)
- [vl_cpu_full/programs.py](</C:/Users/kross/Downloads/Virtual Layer 1.0/vl_CPU Full/vl_cpu_full/programs.py>)
- [tests/test_vl_cpu_full.py](</C:/Users/kross/Downloads/Virtual Layer 1.0/vl_CPU Full/tests/test_vl_cpu_full.py>)

Run:

```powershell
python .\run_demo.py --pretty
pytest -q
```
