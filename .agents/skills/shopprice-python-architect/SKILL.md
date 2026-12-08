---
name: shopprice-python-architect
description: >-
  FastAPI, Jinja2, HTMX partial-swap (HX-Request), Pydantic v2, and Kirana pricing math
  (float margin_percent, math.ceil 500/250/100 sub-unit splits) for ShopPrice.
---

# ShopPrice Python Architect

Use this skill whenever designing or implementing Python backend modules, FastAPI routers, Jinja2 templates, or pricing services in `/home/pi/ShopPrice`.

## 1. Stack & Code Discipline
- **Python 3.11+ only** (`3.11.11` production target on Render, `3.13.5` on local RPi 4 CLI).
- **Frameworks**: FastAPI, Uvicorn, Jinja2, HTMX, Pydantic v2 (`BaseSettings` / `BaseModel`).
- **Strictly Forbidden**: React, Node.js, `npm`/`npx`/`webpack`/`vite`, ORMs that hide SQL/RLS, and `APScheduler` in the target runtime.
- Write clean, idiomatic, minimal, senior-grade Python without speculative abstractions or boilerplate bloat.

## 2. HTMX Partial-Swap Contract (`FR-11`)
- Inspect `request.headers.get("HX-Request") == "true"` on dynamic endpoints (`/`, `/admin`, `/metrics`).
- When `HX-Request: true`: return ONLY the targeted Jinja2 partial fragment (e.g., `#product-grid`, `#logs-table`, `#metrics-results`) and include `Vary: HX-Request` on the response.
- When `HX-Request` is absent: return the full Jinja2 page (inheriting `base.html`) or `303 See Other` PRG redirects on state mutations (`POST /admin/log`, `POST /admin/categories`, `POST /login`, `POST /register`, `POST /logout`).
- Preserve clean separation between routers (`app/routers/`) and domain services (`app/services/`).

## 3. Kirana Pricing & Trend Engine (`FR-03`, `FR-07`, `FR-10`)
- **Currency & Units**: All monetary figures in Indian Rupees (`₹` / `INR`). Supported units: `kg`, `g`, `L`, `ml`, `pcs`; bulk formats: `bag`, `box`, `sheets`, `pieces`.
- **Precision Rules**:
  - Monetary prices (`vendor_bulk_price`, `unit_cost_price`, `selling_price_per_unit`, `previous_unit_price`) are stored as exact `NUMERIC` in PostgreSQL and computed safely (`Decimal` / rounded to 2 decimal places) — never `FLOAT` in DB.
  - `margin_percent` **may be float** (e.g., `12.5` or calculated `float`).
- **Formulas**:
  - `unit_cost = vendor_bulk_price / quantity_per_bulk` (for `sheets`, `quantity_per_bulk = num_sheets * items_per_sheet`).
  - Given `margin_percent`: `selling_price = unit_cost * (1 + margin_percent / 100)`.
  - Given `selling_price`: `margin_percent = ((selling_price - unit_cost) / unit_cost) * 100`.
  - **Sub-unit splits (`500`, `250`, `100`)** for weight/volume items (`kg`, `g`, `L`, `ml`): round **up** to whole rupees using `math.ceil`:
    - `500` -> `math.ceil(selling_price * 0.50)`
    - `250` -> `math.ceil(selling_price * 0.25)`
    - `100` -> `math.ceil(selling_price * 0.10)`
    - Non-weight items (`pcs`) return `{}` (omit sub-units).
- **Price Trend**: Compare current `unit_cost` vs most recent prior `purchase_date` `unit_cost_price` for `(user_id, product_id)`: `hike` (`>`), `drop` (`<`), `stable` (`==` or no prior purchase).
