"""Tests for Issue #2 & Issue #46: SQL migrations, schema parity, and RLS policies."""

import re
from pathlib import Path

import pytest

INITIAL_MIGRATION = Path("supabase/migrations/001_initial_schema.sql")
MIGRATION_002 = Path("supabase/migrations/002_align_schema_and_rls.sql")
AUTHORITATIVE_SCHEMA = Path("schema.sql")

PUBLIC_TABLES = ("categories", "products", "purchase_logs")
LEGACY_FOR_ALL_POLICIES = {
    "categories": "Users manage own categories",
    "products": "Users manage own products",
    "purchase_logs": "Users manage own purchase logs",
}

MONETARY_AND_QTY_TYPES = {
    "vendor_bulk_price": r"NUMERIC\(\s*12\s*,\s*2\s*\)",
    "quantity_per_bulk": r"NUMERIC\(\s*12\s*,\s*3\s*\)",
    "unit_cost_price": r"NUMERIC\(\s*12\s*,\s*2\s*\)",
    "selling_price_per_unit": r"NUMERIC\(\s*12\s*,\s*2\s*\)",
    "previous_unit_price": r"NUMERIC\(\s*12\s*,\s*2\s*\)",
}

CANONICAL_INDEXES = {
    "idx_categories_user_name": r"public\.categories\s*\(\s*user_id\s*,\s*name\s*\)",
    "idx_products_user_name": r"public\.products\s*\(\s*user_id\s*,\s*name\s*\)",
    "idx_products_category_id": r"public\.products\s*\(\s*category_id\s*\)",
    "idx_purchase_logs_user_product_date": (
        r"public\.purchase_logs\s*\(\s*user_id\s*,\s*product_id\s*,"
        r"\s*purchase_date\s+DESC\s*,\s*created_at\s+DESC\s*\)"
    ),
    "idx_purchase_logs_user_vendor": (
        r"public\.purchase_logs\s*\(\s*user_id\s*,\s*vendor_name\s*\)"
    ),
}

STORAGE_POLICIES = (
    ("product_images_select_own", "SELECT"),
    ("product_images_insert_own", "INSERT"),
    ("product_images_update_own", "UPDATE"),
    ("product_images_delete_own", "DELETE"),
)

UID_PREDICATE = r"\(\s*select\s+auth\.uid\(\)\s*\)\s*=\s*user_id"
STORAGE_OWNER_PREDICATE = (
    r"bucket_id\s*=\s*'product-images'\s+AND\s+"
    r"\(\s*select\s+auth\.uid\(\)\s*\)::text\s*=\s*\(\s*storage\.foldername\(\s*name\s*\)\s*\)\[1\]"
)


def _strip_comments_and_normalize(sql: str) -> str:
    no_block = re.sub(r"/\*.*?\*/", " ", sql, flags=re.DOTALL)
    no_line = re.sub(r"--[^\n]*", " ", no_block)
    return re.sub(r"\s+", " ", no_line).strip()


def _read_normalized(path: Path) -> str:
    assert path.exists(), f"Expected SQL file to exist: {path}"
    return _strip_comments_and_normalize(path.read_text(encoding="utf-8"))


def _extract_do_blocks(norm_sql: str) -> list[str]:
    return [
        match.group(0)
        for match in re.finditer(
            r"\bDO\s+\$([A-Za-z_]*)\$.*?\bEND\s*\$\1\$\s*;",
            norm_sql,
            flags=re.IGNORECASE,
        )
    ]


def _extract_create_table_block(norm_sql: str, table: str) -> str:
    match = re.search(
        rf"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?public\.{table}\s*\(.*?\)\s*;",
        norm_sql,
        flags=re.IGNORECASE,
    )
    assert match is not None, f"Missing CREATE TABLE block for public.{table}"
    return match.group(0)


def _extract_policy_statement(norm_sql: str, policy_name: str) -> str:
    pattern = re.compile(
        rf'CREATE\s+POLICY\s+"?{re.escape(policy_name)}"?\s+.*?;',
        flags=re.IGNORECASE,
    )
    match = pattern.search(norm_sql)
    assert match is not None, f"Missing CREATE POLICY statement for {policy_name}"
    return match.group(0)


def _assert_drop_before_create_policy(
    norm_sql: str, table_ref: str, policy_name: str
) -> None:
    drop_match = re.search(
        rf'DROP\s+POLICY\s+IF\s+EXISTS\s+"?{re.escape(policy_name)}"?\s+ON\s+{table_ref}\s*;',
        norm_sql,
        flags=re.IGNORECASE,
    )
    create_match = re.search(
        rf'CREATE\s+POLICY\s+"?{re.escape(policy_name)}"?\s+ON\s+{table_ref}\b',
        norm_sql,
        flags=re.IGNORECASE,
    )
    assert drop_match is not None, f"Missing DROP POLICY IF EXISTS for {policy_name} on {table_ref}"
    assert create_match is not None, f"Missing CREATE POLICY for {policy_name} on {table_ref}"
    assert drop_match.start() < create_match.start(), (
        f"DROP POLICY IF EXISTS must precede CREATE POLICY for {policy_name}"
    )


def _policy_matches_exact_clauses(
    stmt: str, table_ref: str, policy_name: str, op: str, pred: str
) -> bool:
    if op in ("SELECT", "DELETE"):
        clause = rf"USING\s*\(\s*\(*\s*{pred}\s*\)*\s*\)"
    elif op == "INSERT":
        clause = rf"WITH\s+CHECK\s*\(\s*\(*\s*{pred}\s*\)*\s*\)"
    elif op == "UPDATE":
        clause = (
            rf"USING\s*\(\s*\(*\s*{pred}\s*\)*\s*\)\s+"
            rf"WITH\s+CHECK\s*\(\s*\(*\s*{pred}\s*\)*\s*\)"
        )
    else:
        raise ValueError(f"Unsupported policy op: {op}")

    full_pattern = (
        rf'CREATE\s+POLICY\s+"?{re.escape(policy_name)}"?\s+ON\s+{table_ref}\s+'
        rf"FOR\s+{op}\s+TO\s+authenticated\s+{clause}\s*;"
    )
    return re.fullmatch(full_pattern, stmt.strip(), flags=re.IGNORECASE) is not None


def _count_guarded_add_constraints(norm_sql: str) -> tuple[int, int]:
    all_adds = re.findall(
        r"ALTER\s+TABLE\s+public\.\w+\s+ADD\s+CONSTRAINT\s+\w+",
        norm_sql,
        flags=re.IGNORECASE,
    )
    guarded_adds = 0
    if_block_re = re.compile(
        r"\bIF\s+NOT\s+EXISTS\s*\((.*?)\)\s*THEN\s+(.*?)\bEND\s+IF\s*;",
        flags=re.IGNORECASE,
    )
    for block in _extract_do_blocks(norm_sql):
        for cond, body in if_block_re.findall(block):
            then_body = re.split(
                r"\b(?:ELSE|ELSIF)\b", body, maxsplit=1, flags=re.IGNORECASE
            )[0]
            adds_in_body = re.findall(
                r"ALTER\s+TABLE\s+public\.\w+\s+ADD\s+CONSTRAINT\s+\w+",
                then_body,
                flags=re.IGNORECASE,
            )
            if adds_in_body:
                assert re.search(r"(?:pg_catalog\.)?pg_constraint", cond, re.IGNORECASE), (
                    f"IF NOT EXISTS condition must inspect pg_constraint: {cond}"
                )
                guarded_adds += len(adds_in_body)
    return len(all_adds), guarded_adds


def _split_sql_tuple(tuple_text: str) -> list[str]:
    items: list[str] = []
    current: list[str] = []
    depth = 0
    in_quote = False
    i = 0
    while i < len(tuple_text):
        ch = tuple_text[i]
        if ch == "'":
            in_quote = not in_quote
            current.append(ch)
        elif not in_quote:
            if ch in "([":
                depth += 1
                current.append(ch)
            elif ch in ")]":
                depth -= 1
                current.append(ch)
            elif ch == "," and depth == 0:
                items.append("".join(current).strip())
                current = []
                i += 1
                continue
            else:
                current.append(ch)
        else:
            current.append(ch)
        i += 1
    if current:
        items.append("".join(current).strip())
    return items


def test_initial_schema_has_rls_and_composite_pk():
    sql = Path("supabase/migrations/001_initial_schema.sql").read_text(encoding="utf-8")
    assert "PRIMARY KEY (purchase_date, id)" in sql
    assert "ALTER TABLE public.categories ENABLE ROW LEVEL SECURITY;" in sql
    assert "ALTER TABLE public.products ENABLE ROW LEVEL SECURITY;" in sql
    assert "ALTER TABLE public.purchase_logs ENABLE ROW LEVEL SECURITY;" in sql
    assert "auth.uid() = user_id" in sql


@pytest.mark.parametrize("sql_path", [INITIAL_MIGRATION, AUTHORITATIVE_SCHEMA])
def test_schema_and_initial_migration_preserve_pk_and_monetary_precision(sql_path: Path):
    norm_sql = _read_normalized(sql_path)
    assert re.search(
        r"PRIMARY\s+KEY\s*\(\s*purchase_date\s*,\s*id\s*\)", norm_sql, re.IGNORECASE
    ), f"{sql_path} must preserve composite PRIMARY KEY (purchase_date, id)"

    for column, type_pattern in MONETARY_AND_QTY_TYPES.items():
        assert re.search(rf"\b{column}\s+{type_pattern}", norm_sql, re.IGNORECASE), (
            f"{sql_path} must declare {column} with exact {type_pattern}"
        )


def test_margin_percent_type_alignment_and_precision_guardrail():
    initial_sql = _read_normalized(INITIAL_MIGRATION)
    schema_sql = _read_normalized(AUTHORITATIVE_SCHEMA)
    mig_sql = _read_normalized(MIGRATION_002)

    assert re.search(
        r"\bmargin_percent\s+NUMERIC\(\s*8\s*,\s*2\s*\)\s+NOT\s+NULL\b",
        initial_sql,
        re.IGNORECASE,
    )
    assert re.search(
        r"\bmargin_percent\s+DOUBLE\s+PRECISION\s+NOT\s+NULL\s+CHECK\s*\(\s*margin_percent\s*>=\s*-100\s*\)",
        schema_sql,
        re.IGNORECASE,
    )

    alter_match = re.search(
        r"ALTER\s+TABLE\s+public\.purchase_logs\s+ALTER\s+COLUMN\s+margin_percent\s+"
        r"(?:SET\s+DATA\s+)?TYPE\s+DOUBLE\s+PRECISION\b",
        mig_sql,
        re.IGNORECASE,
    )
    assert alter_match is not None, "002 must alter purchase_logs.margin_percent to DOUBLE PRECISION"

    check_match = re.search(
        r"CHECK\s*\(\s*margin_percent\s*>=\s*-100\s*\)", mig_sql, re.IGNORECASE
    )
    assert check_match is not None, "002 must add CHECK (margin_percent >= -100)"
    assert alter_match.start() < check_match.start(), (
        "ALTER COLUMN margin_percent TYPE DOUBLE PRECISION must run before margin_percent CHECK"
    )

    do_blocks = _extract_do_blocks(mig_sql)
    alter_blocks = [
        b for b in do_blocks if "margin_percent" in b.lower() and "alter column" in b.lower()
    ]
    assert alter_blocks, "ALTER COLUMN margin_percent must be wrapped in an idempotent DO block"
    assert any(
        "pg_attribute" in b.lower() or "information_schema.columns" in b.lower()
        for b in alter_blocks
    ), "ALTER COLUMN margin_percent DO block must guard against redundant rewrites"

    for col in MONETARY_AND_QTY_TYPES:
        assert not re.search(
            rf"ALTER\s+COLUMN\s+{col}\b", mig_sql, re.IGNORECASE
        ), f"002 must never alter monetary/quantity column {col}"

    assert not re.search(r"\b(?:FLOAT|REAL)\b", mig_sql, re.IGNORECASE)
    for dp_match in re.finditer(r"DOUBLE\s+PRECISION", mig_sql, re.IGNORECASE):
        context = mig_sql[max(0, dp_match.start() - 80) : dp_match.end() + 40]
        assert "margin_percent" in context.lower(), (
            f"DOUBLE PRECISION may only be used for margin_percent, got: {context}"
        )


def test_required_check_and_unique_constraints_present():
    schema_sql = _read_normalized(AUTHORITATIVE_SCHEMA)
    mig_sql = _read_normalized(MIGRATION_002)

    # Verify per-table constraints directly inside each CREATE TABLE block in schema.sql.
    categories_ddl = _extract_create_table_block(schema_sql, "categories")
    products_ddl = _extract_create_table_block(schema_sql, "products")
    purchase_logs_ddl = _extract_create_table_block(schema_sql, "purchase_logs")

    unit_type_check_pattern = (
        r"(?i:CHECK)\s*\(\s*(?i:unit_type)\s+(?i:IN)\s*"
        r"\(\s*'kg'\s*,\s*'g'\s*,\s*'L'\s*,\s*'ml'\s*,\s*'pcs'\s*\)\s*\)"
    )

    assert re.search(
        r"name\s+TEXT\s+NOT\s+NULL\s+CHECK\s*\(\s*char_length\(\s*(?:b?trim)\(\s*name\s*\)\s*\)\s*>\s*0\s*\)",
        categories_ddl,
        re.IGNORECASE,
    ), "schema.sql public.categories must enforce char_length(trim(name)) > 0"
    assert re.search(
        r"name\s+TEXT\s+NOT\s+NULL\s+CHECK\s*\(\s*char_length\(\s*(?:b?trim)\(\s*name\s*\)\s*\)\s*>\s*0\s*\)",
        products_ddl,
        re.IGNORECASE,
    ), "schema.sql public.products must enforce char_length(trim(name)) > 0"
    assert re.search(
        unit_type_check_pattern,
        products_ddl,
    ), "schema.sql public.products must enforce case-sensitive unit_type CHECK"
    assert re.search(
        r"UNIQUE\s*\(\s*user_id\s*,\s*name\s*\)", products_ddl, re.IGNORECASE
    ), "schema.sql public.products must enforce UNIQUE (user_id, name)"
    assert re.search(
        r"vendor_name\s+TEXT\s+NOT\s+NULL\s+CHECK\s*\(\s*char_length\(\s*(?:b?trim)\(\s*vendor_name\s*\)\s*\)\s*>\s*0\s*\)",
        purchase_logs_ddl,
        re.IGNORECASE,
    ), "schema.sql public.purchase_logs must enforce char_length(trim(vendor_name)) > 0"
    assert re.search(
        r"CHECK\s*\(\s*margin_percent\s*>=\s*-100\s*\)", purchase_logs_ddl, re.IGNORECASE
    )
    assert re.search(
        r"CHECK\s*\(\s*previous_unit_price\s+IS\s+NULL\s+OR\s+previous_unit_price\s*>=\s*0\s*\)",
        purchase_logs_ddl,
        re.IGNORECASE,
    )

    # Verify per-table ALTER TABLE ... ADD CONSTRAINT statements in 002_align_schema_and_rls.sql.
    expected_002_constraints = [
        (
            "categories",
            r"CHECK\s*\(\s*char_length\(\s*(?:b?trim)\(\s*name\s*\)\s*\)\s*>\s*0\s*\)",
            re.IGNORECASE,
        ),
        (
            "products",
            r"CHECK\s*\(\s*char_length\(\s*(?:b?trim)\(\s*name\s*\)\s*\)\s*>\s*0\s*\)",
            re.IGNORECASE,
        ),
        (
            "products",
            unit_type_check_pattern,
            0,
        ),
        ("products", r"UNIQUE\s*\(\s*user_id\s*,\s*name\s*\)", re.IGNORECASE),
        (
            "purchase_logs",
            r"CHECK\s*\(\s*char_length\(\s*(?:b?trim)\(\s*vendor_name\s*\)\s*\)\s*>\s*0\s*\)",
            re.IGNORECASE,
        ),
        ("purchase_logs", r"CHECK\s*\(\s*margin_percent\s*>=\s*-100\s*\)", re.IGNORECASE),
        (
            "purchase_logs",
            r"CHECK\s*\(\s*previous_unit_price\s+IS\s+NULL\s+OR\s+previous_unit_price\s*>=\s*0\s*\)",
            re.IGNORECASE,
        ),
    ]
    for table, constraint_pattern, flags in expected_002_constraints:
        assert re.search(
            rf"(?i:ALTER\s+TABLE\s+public\.{table}\s+ADD\s+CONSTRAINT)\s+\w+\s+{constraint_pattern}",
            mig_sql,
            flags,
        ), f"002 missing ALTER TABLE public.{table} ADD CONSTRAINT matching {constraint_pattern}"


def test_migration_002_constraints_use_idempotent_do_guards():
    mig_sql = _read_normalized(MIGRATION_002)

    assert "CREATE EXTENSION IF NOT EXISTS pgcrypto" in mig_sql
    assert not re.search(r"ADD\s+CONSTRAINT\s+IF\s+NOT\s+EXISTS", mig_sql, re.IGNORECASE), (
        "PostgreSQL does not support ADD CONSTRAINT IF NOT EXISTS"
    )

    total_adds, guarded_adds = _count_guarded_add_constraints(mig_sql)
    assert total_adds >= 7, (
        "002 must add all 7 missing CHECK and UNIQUE constraints across categories, products, and purchase_logs"
    )
    assert guarded_adds == total_adds, (
        "Every ADD CONSTRAINT statement in 002 must sit inside IF NOT EXISTS (...) THEN ... END IF;"
    )

    # Negative checks: ADD CONSTRAINT placed after END IF; or inside an ELSE branch must fail.
    unguarded_after_end_if = _strip_comments_and_normalize("""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_catalog.pg_constraint) THEN
                NULL;
            END IF;
            ALTER TABLE public.categories ADD CONSTRAINT unguarded_chk CHECK (true);
        END $$;
    """)
    bad_total, bad_guarded = _count_guarded_add_constraints(unguarded_after_end_if)
    assert bad_total == 1 and bad_guarded == 0

    unguarded_in_else = _strip_comments_and_normalize("""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_catalog.pg_constraint) THEN
                NULL;
            ELSE
                ALTER TABLE public.categories ADD CONSTRAINT else_chk CHECK (true);
            END IF;
        END $$;
    """)
    else_total, else_guarded = _count_guarded_add_constraints(unguarded_in_else)
    assert else_total == 1 and else_guarded == 0


def test_migration_002_fallback_constraint_regexes_match_pg_and_reject_adversarial():
    mig_raw = MIGRATION_002.read_text(encoding="utf-8")
    norm_sql = _strip_comments_and_normalize(mig_raw)

    extracted: dict[str, tuple[int, str]] = {}
    regex_pattern = re.compile(
        r"c\.conname\s*=\s*'([a-z0-9_]+)'"
        r".*?pg_catalog\.pg_get_constraintdef\(\s*c\.oid\s*\)\s*(~[\*]?)\s*'((?:[^']|'')*)'",
        flags=re.IGNORECASE,
    )
    for block in _extract_do_blocks(norm_sql):
        match = regex_pattern.search(block)
        if match:
            conname, op, raw_pg_re = match.groups()
            py_re = raw_pg_re.replace("''", "'").replace(r"\m", r"\b").replace(r"\M", r"\b")
            flags = re.IGNORECASE if op == "~*" else 0
            extracted[conname] = (flags, py_re)

    expected_cases = {
        "categories_name_check": (
            [
                "CHECK ((char_length(btrim(name)) > 0))",
                "CHECK (char_length(trim(name)) > 0)",
                'CHECK ((char_length(btrim("name")) > 0))',
            ],
            [
                "CHECK (((char_length(btrim(name)) > 0) OR true))",
                "CHECK ((NOT (char_length(btrim(name)) > 0)))",
                "CHECK ((char_length(btrim(name)) > 0.5))",
                "CHECK ((char_length(btrim(name)) > 1))",
            ],
        ),
        "products_name_check": (
            [
                "CHECK ((char_length(btrim(name)) > 0))",
                "CHECK (char_length(trim(name)) > 0)",
            ],
            [
                "CHECK (((char_length(btrim(name)) > 0) OR true))",
                "CHECK ((NOT (char_length(btrim(name)) > 0)))",
                "CHECK ((char_length(btrim(name)) > 0.5))",
            ],
        ),
        "products_unit_type_check": (
            [
                "CHECK ((unit_type = ANY (ARRAY['kg'::text, 'g'::text, 'L'::text, 'ml'::text, 'pcs'::text])))",
                "CHECK ((unit_type = ANY (ARRAY['kg'::character varying, 'g'::character varying, 'L'::character varying, 'ml'::character varying, 'pcs'::character varying])))",
                "CHECK (unit_type IN ('kg', 'g', 'L', 'ml', 'pcs'))",
            ],
            [
                "CHECK ((unit_type = ANY (ARRAY['kg'::text, 'g'::text, 'L'::text, 'ml'::text, 'pcs'::text, 'box'::text])))",
                "CHECK (((unit_type = ANY (ARRAY['kg'::text, 'g'::text, 'L'::text, 'ml'::text, 'pcs'::text])) OR true))",
                "CHECK ((NOT (unit_type = ANY (ARRAY['kg'::text, 'g'::text, 'L'::text, 'ml'::text, 'pcs'::text]))))",
                "CHECK ((unit_type = ANY (ARRAY['kg-box'::text, 'g'::text, 'L'::text, 'ml'::text, 'pcs'::text])))",
            ],
        ),
        "products_user_id_name_key": (
            [
                "UNIQUE (user_id, name)",
                'UNIQUE ("user_id", "name")',
            ],
            [
                "UNIQUE (user_id, name, category_id)",
                "UNIQUE (name, user_id)",
            ],
        ),
        "purchase_logs_vendor_name_check": (
            [
                "CHECK ((char_length(btrim(vendor_name)) > 0))",
                "CHECK (char_length(trim(vendor_name)) > 0)",
            ],
            [
                "CHECK (((char_length(btrim(vendor_name)) > 0) OR true))",
                "CHECK ((NOT (char_length(btrim(vendor_name)) > 0)))",
                "CHECK ((char_length(btrim(vendor_name)) > 0.5))",
            ],
        ),
        "purchase_logs_margin_percent_check": (
            [
                "CHECK ((margin_percent >= ('-100'::integer)::double precision))",
                "CHECK ((margin_percent >= (-100)::double precision))",
                "CHECK ((margin_percent >= '-100'::double precision))",
                "CHECK (margin_percent >= -100)",
            ],
            [
                "CHECK (((margin_percent >= ('-100'::integer)::double precision) OR true))",
                "CHECK ((NOT (margin_percent >= ('-100'::integer)::double precision)))",
                "CHECK ((margin_percent >= (('-100'::integer * 2))::double precision))",
                "CHECK ((margin_percent >= ('-1000'::integer)::double precision))",
                "CHECK ((margin_percent >= -1000))",
            ],
        ),
        "purchase_logs_previous_unit_price_check": (
            [
                "CHECK (((previous_unit_price IS NULL) OR (previous_unit_price >= (0)::numeric)))",
                "CHECK ((previous_unit_price IS NULL OR previous_unit_price >= 0))",
                "CHECK (((previous_unit_price IS NULL) OR (previous_unit_price >= '0'::numeric)))",
            ],
            [
                "CHECK ((((previous_unit_price IS NULL) OR (previous_unit_price >= (0)::numeric)) OR true))",
                "CHECK ((NOT ((previous_unit_price IS NULL) OR (previous_unit_price >= (0)::numeric))))",
                "CHECK (((previous_unit_price IS NULL) OR (previous_unit_price >= 0.5)))",
                "CHECK (((previous_unit_price IS NULL) OR (previous_unit_price >= '-1'::integer)))",
            ],
        ),
    }

    assert set(expected_cases).issubset(extracted.keys()), (
        f"Missing pg_get_constraintdef regexes for: {set(expected_cases) - set(extracted.keys())}"
    )

    for conname, (valid_forms, adversarial_forms) in expected_cases.items():
        flags, py_re = extracted[conname]
        for valid in valid_forms:
            assert re.search(py_re, valid, flags), (
                f"{conname} fallback regex {py_re!r} failed to match valid PG form: {valid!r}"
            )
        for bad in adversarial_forms:
            assert not re.search(py_re, bad, flags), (
                f"{conname} fallback regex {py_re!r} must reject adversarial form: {bad!r}"
            )


@pytest.mark.parametrize("sql_path", [AUTHORITATIVE_SCHEMA, MIGRATION_002])
@pytest.mark.parametrize("table", PUBLIC_TABLES)
def test_public_tables_rls_and_least_privilege_policies(sql_path: Path, table: str):
    norm_sql = _read_normalized(sql_path)
    table_ref = rf"public\.{table}"

    assert re.search(
        rf"ALTER\s+TABLE\s+{table_ref}\s+ENABLE\s+ROW\s+LEVEL\s+SECURITY\s*;",
        norm_sql,
        re.IGNORECASE,
    ), f"{sql_path} must enable RLS on public.{table}"

    assert not re.search(
        rf"CREATE\s+POLICY\s+.*?\bON\s+{table_ref}\b.*?\bFOR\s+ALL\b",
        norm_sql,
        re.IGNORECASE,
    ), f"{sql_path} must not define coarse FOR ALL policy on public.{table}"

    if sql_path == MIGRATION_002:
        legacy_name = LEGACY_FOR_ALL_POLICIES[table]
        assert re.search(
            rf'DROP\s+POLICY\s+IF\s+EXISTS\s+"?{re.escape(legacy_name)}"?\s+ON\s+{table_ref}\s*;',
            norm_sql,
            re.IGNORECASE,
        ), f"002 must drop legacy policy {legacy_name!r} on public.{table}"

    expected_policies = [f"{table}_{op.lower()}_own" for op in ("SELECT", "INSERT", "UPDATE", "DELETE")]
    found_policies = [
        quoted or unquoted
        for quoted, unquoted in re.findall(
            rf'CREATE\s+POLICY\s+(?:"([^"]+)"|([A-Za-z0-9_]+))\s+ON\s+{table_ref}\b',
            norm_sql,
            flags=re.IGNORECASE,
        )
    ]
    assert set(found_policies) == set(expected_policies) and len(found_policies) == len(
        expected_policies
    ), f"{sql_path} expected exact policies {expected_policies} on public.{table}, got {found_policies}"

    for op in ("SELECT", "INSERT", "UPDATE", "DELETE"):
        policy_name = f"{table}_{op.lower()}_own"
        _assert_drop_before_create_policy(norm_sql, table_ref, policy_name)
        stmt = _extract_policy_statement(norm_sql, policy_name)
        assert _policy_matches_exact_clauses(
            stmt, table_ref, policy_name, op, UID_PREDICATE
        ), f"{sql_path} policy {policy_name} does not strictly match {op} RLS clause: {stmt}"


def test_rls_clause_matcher_rejects_or_true_bypass():
    assert not _policy_matches_exact_clauses(
        'CREATE POLICY "categories_select_own" ON public.categories FOR SELECT TO authenticated '
        "USING (((select auth.uid()) = user_id) OR true);",
        r"public\.categories",
        "categories_select_own",
        "SELECT",
        UID_PREDICATE,
    )
    assert not _policy_matches_exact_clauses(
        'CREATE POLICY "categories_update_own" ON public.categories FOR UPDATE TO authenticated '
        "USING ((select auth.uid()) = user_id) "
        "WITH CHECK (((select auth.uid()) = user_id) OR true);",
        r"public\.categories",
        "categories_update_own",
        "UPDATE",
        UID_PREDICATE,
    )
    assert not _policy_matches_exact_clauses(
        'CREATE POLICY "product_images_select_own" ON storage.objects FOR SELECT TO authenticated '
        "USING ((bucket_id = 'product-images' AND (select auth.uid())::text = (storage.foldername(name))[1]) OR true);",
        r"storage\.objects",
        "product_images_select_own",
        "SELECT",
        STORAGE_OWNER_PREDICATE,
    )


def test_migration_002_drops_legacy_indexes_and_creates_canonical_indexes():
    mig_sql = _read_normalized(MIGRATION_002)
    schema_sql = _read_normalized(AUTHORITATIVE_SCHEMA)

    for legacy_idx in ("idx_purchase_logs_product_date", "idx_purchase_logs_vendor"):
        assert re.search(
            rf"DROP\s+INDEX\s+IF\s+EXISTS\s+(?:public\.)?{legacy_idx}\s*;",
            mig_sql,
            re.IGNORECASE,
        ), f"002 must drop superseded index {legacy_idx}"

    for norm_sql, label in ((mig_sql, MIGRATION_002), (schema_sql, AUTHORITATIVE_SCHEMA)):
        assert not re.search(
            r"CREATE\s+INDEX\s+CONCURRENTLY\b", norm_sql, re.IGNORECASE
        ), f"{label} must not use CONCURRENTLY inside migration transactions"

        for idx_name, target_pattern in CANONICAL_INDEXES.items():
            target_with_opt_btree = target_pattern.replace(
                r"\s*\(", r"(?:\s+USING\s+btree)?\s*\(", 1
            )
            assert re.search(
                rf"CREATE\s+INDEX\s+IF\s+NOT\s+EXISTS\s+{idx_name}\s+ON\s+{target_with_opt_btree}\s*;",
                norm_sql,
                re.IGNORECASE,
            ), f"{label} missing canonical index {idx_name}"


@pytest.mark.parametrize("sql_path", [AUTHORITATIVE_SCHEMA, MIGRATION_002])
def test_storage_bucket_and_objects_rls_hardened(sql_path: Path):
    norm_sql = _read_normalized(sql_path)

    bucket_stmt = re.search(
        r"INSERT\s+INTO\s+storage\.buckets\s*\((.*?)\)\s*VALUES\s*\((.*?)\)\s*"
        r"ON\s+CONFLICT\s*\(\s*id\s*\)\s*DO\s+UPDATE\s+SET\s+(.*?);",
        norm_sql,
        re.IGNORECASE,
    )
    assert bucket_stmt is not None, f"{sql_path} missing storage.buckets ON CONFLICT DO UPDATE"
    cols_raw, vals_raw, update_set = bucket_stmt.groups()
    cols = [c.strip().lower() for c in cols_raw.split(",")]
    vals = _split_sql_tuple(vals_raw)
    assert len(cols) == len(vals), f"{sql_path} storage.buckets column/value count mismatch"
    bucket_row = dict(zip(cols, vals, strict=True))

    assert bucket_row.get("id") == "'product-images'"
    assert bucket_row.get("name") == "'product-images'"
    assert bucket_row.get("public", "").lower() == "false", (
        f"{sql_path} must set VALUES public column explicitly to false"
    )
    assert bucket_row.get("file_size_limit") == "2097152"
    mimes_val = bucket_row.get("allowed_mime_types", "")
    for mime in ("'image/jpeg'", "'image/png'", "'image/webp'"):
        assert mime in mimes_val

    update_set_clean = update_set.strip()
    assert re.search(
        r"(?:^|,)\s*public\s*=\s*(?:EXCLUDED\.public|false)\s*(?:,|$)",
        update_set_clean,
        re.IGNORECASE,
    ), f"{sql_path} ON CONFLICT DO UPDATE must enforce complete public assignment: {update_set}"
    assert re.search(
        r"(?:^|,)\s*file_size_limit\s*=\s*(?:EXCLUDED\.file_size_limit|2097152)\s*(?:,|$)",
        update_set_clean,
        re.IGNORECASE,
    ), f"{sql_path} ON CONFLICT DO UPDATE must enforce complete file_size_limit assignment: {update_set}"
    assert re.search(
        r"(?:^|,)\s*(?i:allowed_mime_types)\s*=\s*"
        r"(?:(?i:EXCLUDED\.allowed_mime_types)|(?i:ARRAY)\s*\[\s*'image/jpeg'\s*,\s*'image/png'\s*,\s*'image/webp'\s*\])\s*(?:,|$)",
        update_set_clean,
    ), f"{sql_path} ON CONFLICT DO UPDATE must enforce complete allowed_mime_types assignment: {update_set}"

    expected_storage_policies = [name for name, _ in STORAGE_POLICIES]
    found_storage_policies = [
        quoted or unquoted
        for quoted, unquoted in re.findall(
            r'CREATE\s+POLICY\s+(?:"([^"]+)"|([A-Za-z0-9_]+))\s+ON\s+storage\.objects\b',
            norm_sql,
            flags=re.IGNORECASE,
        )
    ]
    assert set(found_storage_policies) == set(expected_storage_policies) and len(
        found_storage_policies
    ) == len(expected_storage_policies), (
        f"{sql_path} expected exact storage policies {expected_storage_policies}, got {found_storage_policies}"
    )

    for policy_name, op in STORAGE_POLICIES:
        _assert_drop_before_create_policy(norm_sql, r"storage\.objects", policy_name)
        stmt = _extract_policy_statement(norm_sql, policy_name)
        assert _policy_matches_exact_clauses(
            stmt, r"storage\.objects", policy_name, op, STORAGE_OWNER_PREDICATE
        ), f"{sql_path} storage policy {policy_name} does not strictly match {op} RLS clause: {stmt}"

    assert not re.search(r"ALTER\s+TABLE\s+storage\.objects\b", norm_sql, re.IGNORECASE)
    assert not re.search(r"\bSECURITY\s+DEFINER\b", norm_sql, re.IGNORECASE)
    assert not re.search(r"\bauth\.role\s*\(", norm_sql, re.IGNORECASE)
    assert not re.search(r"\bTO\s+(?:anon|public)\b", norm_sql, re.IGNORECASE)
