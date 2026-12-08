---
trigger: glob
globs: "*.py, requirements*.txt"
---

# Python Backend Standards

- Target **Python 3.11+** (`3.11.11` on Render Free Tier, `3.13.5` on Raspberry Pi 4 CLI).
- Use **FastAPI**, **Uvicorn**, **Jinja2**, **HTMX**, and **Pydantic v2** cleanly with zero speculative boilerplate.
- **Strictly forbid** React, Node.js, `npm`/`npx`/`webpack`/`vite`, and `APScheduler` in the target runtime.
- **HTMX Partial Contract**: When `HX-Request: true` is present on `/`, `/admin`, or `/metrics`, return only the targeted HTML fragment with `Vary: HX-Request`; otherwise return full Jinja2 pages or `303` PRG redirects.
- **Pricing Precision**:
  - Monetary prices (`vendor_bulk_price`, `unit_cost_price`, `selling_price_per_unit`, `previous_unit_price`) must use exact decimal/`NUMERIC` math — never `FLOAT` in DB.
  - `margin_percent` may be float.
  - Weight/volume sub-unit splits (`500`, `250`, `100` for `kg`, `g`, `L`, `ml`) must round **up** to whole rupees (`₹`) using `math.ceil`; `pcs` items omit sub-units.
- Keep `requirements.txt` lean to fit within Render's 512 MB RAM ceiling.
