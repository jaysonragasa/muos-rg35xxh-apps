---
trigger: always_on
---
# Anbernic muOS Apps — SOLID & ARM64 Performance Standards

Apply these standards to all existing and new applications in this workspace:

1. **SOLID Modular Architecture**
   - **Single Responsibility (SRP)**: Never build monolithic 1,000+ line files. Separate constants, SDL2/GLES2 rendering primitives, hardware/filesystem services, business logic/state controllers, UI views, and input controllers into focused package modules.
   - **Open/Closed (OCP)**: Use declarative registries (`@Registry.register`) for extensible collections (built-in apps, screensavers, visualizers, globe styles) so adding new plugins requires no edits to the host shell.
   - **Liskov Substitution & Interface Segregation (LSP / ISP)**: Define small ABC contracts (`BaseMetroApp`, `BaseScreenSaver`, `Win31App`) with clean lifecycle hooks.
   - **Dependency Inversion (DIP)**: Inject renderer/service dependencies or create them via factory registries rather than hardcoding concrete imports in shell orchestrators.

2. **Anbernic RG35XX H (Allwinner H700 / Mali-G31 / Python 3.11) Performance Rules**
   - **SDL2 State Caching**: Cache `SDL_SetRenderDrawBlendMode` state (`_set_blend`) and reset to `-1` after any `libSDL2_gfx` `*RGBA` call.
   - **Zero Per-Primitive Allocations**: Reuse persistent `SDL_Rect`, `SDL_Vertex`, and GLES VBO buffers (`glBufferSubData`) instead of allocating ctypes objects inside render loops.
   - **Metric & Backdrop Caching**: Cache `TTF_SizeUTF8` text measurements (`_measure_cache`) and capture static backdrops once into GPU textures (`capture_to_texture`).
   - **Thermal & Display Safety**: Always keep `ondemand` CPU governor (never `performance`), clear the Mali-G31 tile buffer every frame, and clean up `/tmp` test files + run `sync` after deployments.
   - **Clean Package Deployments**: Every `deploy.py` must recursively upload package subdirectories, remove legacy shadowed `.py` files and stale `__pycache__`, and run `python3 -m py_compile` on all deployed modules.
