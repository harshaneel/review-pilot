from __future__ import annotations

from pathlib import Path

from review_pilot.lib.deps import (
    _extract_imports,
    _resolve_import_to_path,
    get_dependency_files,
)


def test_extract_python_imports(tmp_path: Path) -> None:
    src = tmp_path / "app.py"
    src.write_text(
        "import os\n"
        "from pathlib import Path\n"
        "from mypackage.utils import helper\n"
        "import json\n"
    )
    imports = _extract_imports(src)
    assert "os" in imports
    assert "pathlib" in imports
    assert "mypackage.utils" in imports
    assert "json" in imports


def test_extract_js_imports(tmp_path: Path) -> None:
    src = tmp_path / "index.js"
    src.write_text(
        'import React from "react";\n'
        'import { foo } from "./utils";\n'
        'const bar = require("express");\n'
    )
    imports = _extract_imports(src)
    assert "react" in imports
    assert "./utils" in imports
    assert "express" in imports


def test_extract_ts_imports(tmp_path: Path) -> None:
    src = tmp_path / "handler.ts"
    src.write_text(
        'import type { Request } from "express";\n'
        'import { db } from "../lib/database";\n'
    )
    imports = _extract_imports(src)
    assert "express" in imports
    assert "../lib/database" in imports


def test_extract_go_imports(tmp_path: Path) -> None:
    src = tmp_path / "main.go"
    src.write_text(
        'package main\n\n'
        'import (\n'
        '    "fmt"\n'
        '    "net/http"\n'
        ')\n'
    )
    imports = _extract_imports(src)
    assert "fmt" in imports
    assert "net/http" in imports


def test_extract_rust_imports(tmp_path: Path) -> None:
    src = tmp_path / "main.rs"
    src.write_text(
        "use std::io;\n"
        "use crate::config::Settings;\n"
        "use super::utils::helper;\n"
        "mod routes;\n"
    )
    imports = _extract_imports(src)
    assert "std::io" in imports
    assert "crate::config::Settings" in imports
    assert "super::utils::helper" in imports
    assert "routes" in imports


def test_extract_unsupported_lang_returns_empty(tmp_path: Path) -> None:
    src = tmp_path / "main.c"
    src.write_text('#include "header.h"\n')
    assert _extract_imports(src) == []


def test_extract_binary_file_returns_empty(tmp_path: Path) -> None:
    src = tmp_path / "data.py"
    src.write_bytes(b"\x80\x81\x82\x83")
    # Should not crash, returns whatever regex finds (likely empty)
    result = _extract_imports(src)
    assert isinstance(result, list)


def test_resolve_python_dotted_import(tmp_path: Path) -> None:
    (tmp_path / "mypackage").mkdir()
    target = tmp_path / "mypackage" / "utils.py"
    target.write_text("# utils")
    source = tmp_path / "app.py"
    source.write_text("")

    resolved = _resolve_import_to_path(tmp_path, "mypackage.utils", source)
    assert resolved is not None
    assert resolved.name == "utils.py"


def test_resolve_python_init_import(tmp_path: Path) -> None:
    pkg = tmp_path / "mypackage"
    pkg.mkdir()
    init = pkg / "__init__.py"
    init.write_text("# init")
    source = tmp_path / "app.py"
    source.write_text("")

    resolved = _resolve_import_to_path(tmp_path, "mypackage", source)
    assert resolved is not None
    assert resolved.name == "__init__.py"


def test_resolve_relative_js_import(tmp_path: Path) -> None:
    lib = tmp_path / "lib"
    lib.mkdir()
    target = lib / "utils.js"
    target.write_text("// utils")
    source = lib / "index.js"
    source.write_text("")

    resolved = _resolve_import_to_path(tmp_path, "./utils", source)
    assert resolved is not None
    assert resolved.name == "utils.js"


def test_resolve_nonexistent_import(tmp_path: Path) -> None:
    source = tmp_path / "app.py"
    source.write_text("")
    assert _resolve_import_to_path(tmp_path, "nonexistent.module", source) is None


def test_extract_java_imports(tmp_path: Path) -> None:
    src = tmp_path / "App.java"
    src.write_text(
        "package com.example;\n\n"
        "import com.example.utils.Helper;\n"
        "import static com.example.Constants.MAX;\n"
        "import java.util.List;\n"
    )
    imports = _extract_imports(src)
    assert "com.example.utils.Helper" in imports
    assert "com.example.Constants.MAX" in imports
    assert "java.util.List" in imports


def test_extract_kotlin_imports(tmp_path: Path) -> None:
    src = tmp_path / "Main.kt"
    src.write_text(
        "package com.example\n\n"
        "import com.example.service.UserService\n"
        "import kotlin.collections.List\n"
    )
    imports = _extract_imports(src)
    assert "com.example.service.UserService" in imports
    assert "kotlin.collections.List" in imports


def test_extract_ruby_require(tmp_path: Path) -> None:
    src = tmp_path / "app.rb"
    src.write_text(
        'require "json"\n'
        "require 'net/http'\n"
        'require_relative "lib/helper"\n'
    )
    imports = _extract_imports(src)
    assert "json" in imports
    assert "net/http" in imports
    assert "lib/helper" in imports


def test_resolve_java_import(tmp_path: Path) -> None:
    pkg = tmp_path / "com" / "example" / "utils"
    pkg.mkdir(parents=True)
    target = pkg / "Helper.java"
    target.write_text("// helper")
    source = tmp_path / "App.java"
    source.write_text("")

    resolved = _resolve_import_to_path(tmp_path, "com.example.utils.Helper", source)
    assert resolved is not None
    assert resolved.name == "Helper.java"


def test_resolve_java_src_main_layout(tmp_path: Path) -> None:
    pkg = tmp_path / "src" / "main" / "java" / "com" / "example"
    pkg.mkdir(parents=True)
    target = pkg / "App.java"
    target.write_text("// app")
    source = tmp_path / "Test.java"
    source.write_text("")

    resolved = _resolve_import_to_path(tmp_path, "com.example.App", source)
    assert resolved is not None
    assert resolved.name == "App.java"


def test_resolve_rust_crate_import(tmp_path: Path) -> None:
    src = tmp_path / "src"
    src.mkdir()
    (src / "config").mkdir()
    target = src / "config" / "mod.rs"
    target.write_text("// config mod")
    source = src / "main.rs"
    source.write_text("")

    resolved = _resolve_import_to_path(tmp_path, "crate::config", source)
    assert resolved is not None
    assert resolved.name == "mod.rs"


def test_resolve_rust_file_module(tmp_path: Path) -> None:
    src = tmp_path / "src"
    src.mkdir()
    target = src / "routes.rs"
    target.write_text("// routes")
    source = src / "main.rs"
    source.write_text("")

    resolved = _resolve_import_to_path(tmp_path, "routes", source)
    assert resolved is not None
    assert resolved.name == "routes.rs"


def test_resolve_rust_super_import(tmp_path: Path) -> None:
    src = tmp_path / "src"
    src.mkdir()
    (src / "handlers").mkdir()
    target = src / "utils.rs"
    target.write_text("// utils")
    source = src / "handlers" / "auth.rs"
    source.write_text("")

    resolved = _resolve_import_to_path(tmp_path, "super::utils", source)
    assert resolved is not None
    assert resolved.name == "utils.rs"


def test_resolve_ruby_require(tmp_path: Path) -> None:
    target = tmp_path / "json.rb"
    target.write_text("# json")
    source = tmp_path / "app.rb"
    source.write_text("")

    resolved = _resolve_import_to_path(tmp_path, "json", source)
    assert resolved is not None
    assert resolved.name == "json.rb"


def test_resolve_ruby_lib_convention(tmp_path: Path) -> None:
    lib = tmp_path / "lib"
    lib.mkdir()
    target = lib / "helper.rb"
    target.write_text("# helper")
    source = tmp_path / "app.rb"
    source.write_text("")

    resolved = _resolve_import_to_path(tmp_path, "helper", source)
    assert resolved is not None
    assert resolved.name == "helper.rb"


def test_resolve_ruby_require_relative(tmp_path: Path) -> None:
    lib = tmp_path / "lib"
    lib.mkdir()
    target = lib / "utils.rb"
    target.write_text("# utils")
    source = lib / "app.rb"
    source.write_text("")

    resolved = _resolve_import_to_path(tmp_path, "./utils", source)
    assert resolved is not None
    assert resolved.name == "utils.rb"


def test_get_dependency_files_forward(tmp_path: Path) -> None:
    """Forward deps: files imported by the changed file are included."""
    (tmp_path / ".git").mkdir()
    dep = tmp_path / "utils.py"
    dep.write_text("def helper(): pass\n")
    changed = tmp_path / "app.py"
    changed.write_text("from utils import helper\n")

    deps = get_dependency_files(str(tmp_path), ["app.py"])
    assert "utils.py" in deps


def test_get_dependency_files_excludes_changed(tmp_path: Path) -> None:
    """Changed files themselves should not appear in the dep list."""
    (tmp_path / ".git").mkdir()
    a = tmp_path / "a.py"
    b = tmp_path / "b.py"
    a.write_text("import b\n")
    b.write_text("import a\n")

    deps = get_dependency_files(str(tmp_path), ["a.py", "b.py"])
    assert "a.py" not in deps
    assert "b.py" not in deps
