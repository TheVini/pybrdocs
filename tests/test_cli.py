"""Testes da linha de comando (ADR 0025).

Os números usados vêm da própria biblioteca, com semente fixa, ou são o
exemplo oficial da Receita (LGPD): nenhum dado pessoal real.
"""

import io
import json
import random
import subprocess
import sys

import pytest

from pybrdocs import _cli, cnpj, cpf

VALID_CPF = cpf.generate(rng=random.Random(1))
VALID_CNPJ = "12.ABC.345/01DE-35"  # exemplo oficial da Receita


@pytest.fixture(autouse=True)
def _no_lang_env(monkeypatch):
    """Isola os testes da variável PYBRDOCS_LANG do ambiente."""
    monkeypatch.delenv("PYBRDOCS_LANG", raising=False)


def run(argv, capsys, stdin=None, monkeypatch=None):
    if stdin is not None:
        assert monkeypatch is not None
        monkeypatch.setattr(sys, "stdin", io.StringIO(stdin))
    code = _cli.main(argv)
    out = capsys.readouterr()
    return code, out.out, out.err


def test_validate_valid(capsys):
    assert run(["cpf", "validar", VALID_CPF], capsys) == (0, "válido\n", "")


def test_validate_invalid_gives_reason_without_the_value(capsys):
    bad = "123"
    code, out, err = run(["cpf", "validar", bad], capsys)
    assert code == 1
    assert out == "inválido: CPF deve ter 11 dígitos, mas a entrada tem 3.\n"
    assert bad not in out + err


def test_validate_many_values_exit_1_if_any_invalid(capsys):
    code, out, _ = run(["cpf", "validar", VALID_CPF, "1", VALID_CPF], capsys)
    assert code == 1
    assert out.splitlines()[0] == "válido"
    assert out.splitlines()[1].startswith("inválido: ")
    assert out.splitlines()[2] == "válido"


def test_validate_quiet(capsys):
    assert run(["cpf", "validar", "-q", VALID_CPF], capsys) == (0, "", "")
    assert run(["cpf", "validar", "-q", "1"], capsys) == (1, "", "")


def test_validate_from_stdin(capsys, monkeypatch):
    stdin = f"{VALID_CPF}\r\n1\n\n"
    code, out, _ = run(["cpf", "validar"], capsys, stdin, monkeypatch)
    assert code == 1
    lines = out.splitlines()
    assert lines[0] == "válido"
    assert lines[1].startswith("inválido: ")
    assert lines[2].startswith("inválido: ")  # linha vazia também conta


def test_dash_reads_stdin(capsys, monkeypatch):
    assert run(["cpf", "validar", "-"], capsys, VALID_CPF, monkeypatch)[:2] == (
        0,
        "válido\n",
    )


def test_empty_stdin_is_ok(capsys, monkeypatch):
    assert run(["cpf", "validar"], capsys, "", monkeypatch) == (0, "", "")


def test_long_stdin_line_is_refused_and_discarded(capsys, monkeypatch):
    stdin = "1" * 100_000 + "\n" + VALID_CPF + "\n"
    code, out, _ = run(["cpf", "validar"], capsys, stdin, monkeypatch)
    assert code == 1
    lines = out.splitlines()
    assert lines[0].startswith("inválido: ")
    assert lines[1] == "válido"


def test_long_stdin_line_without_final_newline(capsys, monkeypatch):
    code, out, _ = run(["cpf", "validar"], capsys, "1" * 500, monkeypatch)
    assert (code, len(out.splitlines())) == (1, 1)


def test_format(capsys):
    assert run(["cnpj", "formatar", "12abc34501de35"], capsys) == (
        0,
        "12.ABC.345/01DE-35\n",
        "",
    )


def test_format_invalid_goes_to_stderr_without_the_value(capsys):
    code, out, err = run(["cpf", "formatar", VALID_CPF, "12"], capsys)
    assert code == 1
    assert out.count("\n") == 1
    assert err == "valor 2: CPF deve ter 11 dígitos, mas a entrada tem 2.\n"


def test_format_from_stdin(capsys, monkeypatch):
    code, out, _ = run(["cpf", "formatar"], capsys, f"{VALID_CPF}\n", monkeypatch)
    assert code == 0
    assert cpf.is_valid(out.strip())


def test_generate_is_valid_and_reproducible(capsys):
    first = run(["cpf", "gerar", "--semente", "7", "-n", "3"], capsys)
    second = run(["cpf", "gerar", "--semente", "7", "-n", "3"], capsys)
    assert first == second
    numbers = first[1].split()
    assert len(numbers) == 3 and all(cpf.is_valid(n) for n in numbers)
    assert first[0] == 0


def test_generate_without_seed(capsys):
    code, out, _ = run(["cpf", "gerar"], capsys)
    assert code == 0 and cpf.is_valid(out.strip())


def test_generate_masked(capsys):
    _, out, _ = run(["cpf", "gerar", "--mascara", "--semente", "1"], capsys)
    assert out.strip() == cpf.generate(masked=True, rng=random.Random(1))


def test_generate_alphanumeric_cnpj(capsys):
    _, out, _ = run(["cnpj", "gerar", "--alfanumerico", "--semente", "1"], capsys)
    assert out.strip() == cnpj.generate(alphanumeric=True, rng=random.Random(1))


def test_hyphenated_and_uppercase_document_names(capsys):
    assert run(["TITULO-ELEITOR", "gerar", "--semente", "1"], capsys)[0] == 0


@pytest.mark.parametrize(
    "argv",
    [
        [],
        ["cpf"],
        ["xyz", "validar", "1"],
        ["cpf", "apagar"],
        ["cpf", "gerar", "123"],
        ["cep", "gerar"],
        ["boleto", "gerar"],
        ["cpf", "gerar", "--alfanumerico"],
        ["cpf", "gerar", "-n", "0"],
        ["cpf", "gerar", "-n", "1001"],
        ["cpf", "gerar", "--semente", "abc"],
        ["cpf", "validar", "--mascara", VALID_CPF],
        ["cpf", "validar", "--semente", "1", VALID_CPF],
        ["cpf", "validar", "-n", "2", VALID_CPF],
        ["cpf", "formatar", "--alfanumerico", VALID_CPF],
        ["cpf", "formatar", "-q", VALID_CPF],
    ],
)
def test_usage_errors_exit_2_in_portuguese(argv, capsys):
    with pytest.raises(SystemExit) as info:
        _cli.main(argv)
    assert info.value.code == 2
    err = capsys.readouterr().err
    assert "pybrdocs: erro: " in err
    assert "error:" not in err


def test_help_is_in_portuguese(capsys):
    with pytest.raises(SystemExit) as info:
        _cli.main(["--help"])
    assert info.value.code == 0
    out = capsys.readouterr().out
    assert "códigos de saída" in out and "mostra esta ajuda" in out


def test_main_uses_sys_argv(capsys, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["pybrdocs", "cpf", "validar", VALID_CPF])
    assert _cli.main() == 0
    assert capsys.readouterr().out == "válido\n"


@pytest.mark.parametrize("doc", _cli._DOCUMENTS)
def test_every_document_roundtrips(doc, capsys):
    if doc in {"cep", "boleto", "boleto_arrecadacao"}:
        pytest.skip("não gera")
    code, out, _ = run([doc, "gerar", "--semente", "3"], capsys)
    assert code == 0
    code, out2, _ = run([doc, "validar", out.strip()], capsys)
    assert (code, out2) == (0, "válido\n")


def _module(*args, stdin=None):
    return subprocess.run(
        [sys.executable, "-I", "-m", "pybrdocs", *args],
        capture_output=True,
        text=True,
        input=stdin,
        timeout=60,
        check=False,
    )


def test_dunder_main_exits_with_the_code(monkeypatch):
    import runpy

    monkeypatch.setattr(sys, "argv", ["pybrdocs", "cpf", "validar", "1"])
    # Se outro teste já importou pybrdocs.__main__ (o mutmut roda a suíte numa
    # ordem própria), o runpy emite RuntimeWarning, que o pytest trata como erro.
    monkeypatch.delitem(sys.modules, "pybrdocs.__main__", raising=False)
    with pytest.raises(SystemExit) as info:
        runpy.run_module("pybrdocs", run_name="__main__")
    assert info.value.code == 1


def test_importing_dunder_main_does_not_run_the_cli():
    import importlib

    importlib.import_module("pybrdocs.__main__")  # sem exit: __name__ != "__main__"


def test_python_dash_m():
    result = _module("cpf", "validar", VALID_CPF)
    assert (result.returncode, result.stdout) == (0, "válido\n")
    assert _module("cpf", "validar", "1").returncode == 1
    assert _module().returncode == 2


def test_entry_point_exists():
    from importlib import metadata

    scripts = [e for e in metadata.entry_points(group="console_scripts")]
    assert any(
        e.name == "pybrdocs" and e.value == "pybrdocs._cli:main" for e in scripts
    )


def test_plain_cli_import_loads_only_the_chosen_document():
    result = subprocess.run(
        [
            sys.executable,
            "-I",
            "-c",
            "import sys; from pybrdocs import _cli; _cli.main(['cpf','validar','1']);"
            "print(sorted(m for m in sys.modules if m.startswith('pybrdocs.') and "
            "m.rsplit('.',1)[1] in {'cnpj','cep','nome','feriados'}))",
        ],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.stdout.strip().endswith("[]")


# --- Idioma (ADR 0026) ---------------------------------------------------


def test_text_tables_have_the_same_keys():
    assert _cli._TEXT["pt"].keys() == _cli._TEXT["en"].keys()


def test_default_is_portuguese_even_with_a_foreign_system_locale(capsys, monkeypatch):
    for name in ("LANG", "LC_ALL", "LANGUAGE", "LC_MESSAGES"):
        monkeypatch.setenv(name, "en_US.UTF-8")
    assert run(["cpf", "validar", VALID_CPF], capsys) == (0, "válido\n", "")


def test_english_validate(capsys):
    assert run(["--lang", "en", "cpf", "validate", VALID_CPF], capsys) == (
        0,
        "valid\n",
        "",
    )
    code, out, err = run(["--lang", "en", "cpf", "validate", "123"], capsys)
    assert (code, out, err) == (1, "invalid: wrong length\n", "")


def test_english_reason_categories(capsys):
    cases = {
        "158.813.998-04": "wrong check digit",
        "111.111.111-11": "invalid format",
        "12": "wrong length",
    }
    for value, reason in cases.items():
        code, out, _ = run(["--lang=en", "cpf", "validate", value], capsys)
        assert (code, out) == (1, f"invalid: {reason}\n")
        assert value not in out


def test_english_reason_fallback_for_a_base_error():
    assert _cli._reason(_cli.ValidationError("x"), "en") == "invalid"


def test_english_format_and_error(capsys):
    assert run(["--lang", "en", "cnpj", "format", "12abc34501de35"], capsys) == (
        0,
        "12.ABC.345/01DE-35\n",
        "",
    )
    code, out, err = run(["--lang", "en", "cpf", "format", VALID_CPF, "12"], capsys)
    assert code == 1
    assert err == "value 2: wrong length\n"
    assert "12" not in out.replace(VALID_CPF, "")


def test_english_generate_with_english_options(capsys):
    code, out, _ = run(
        ["--lang", "en", "cpf", "generate", "--mask", "--seed", "7", "--count", "2"],
        capsys,
    )
    assert code == 0
    expected = random.Random(7)
    assert out.split() == [
        cpf.generate(masked=True, rng=expected),
        cpf.generate(masked=True, rng=expected),
    ]


def test_english_alphanumeric_and_quiet_aliases(capsys):
    _, out, _ = run(["cnpj", "gerar", "--alphanumeric", "--seed", "1"], capsys)
    assert out.strip() == cnpj.generate(alphanumeric=True, rng=random.Random(1))
    assert run(["cpf", "validar", "--quiet", "1"], capsys) == (1, "", "")


@pytest.mark.parametrize(
    ("alias", "canonical"),
    [("validate", "validar"), ("format", "formatar"), ("generate", "gerar")],
)
def test_command_aliases_match_the_portuguese_names(alias, canonical, capsys):
    tail = ["--semente", "4"] if canonical == "gerar" else [VALID_CPF]
    pt = run(["cpf", canonical, *tail], capsys)
    en = run(["cpf", alias.upper(), *tail], capsys)
    # sem --lang, a saída continua em português nos dois nomes
    assert pt == en


def test_env_var_selects_english(capsys, monkeypatch):
    monkeypatch.setenv("PYBRDOCS_LANG", "en")
    assert run(["cpf", "validate", VALID_CPF], capsys) == (0, "valid\n", "")


def test_lang_flag_beats_env_var(capsys, monkeypatch):
    monkeypatch.setenv("PYBRDOCS_LANG", "en")
    assert run(["--lang", "pt", "cpf", "validar", VALID_CPF], capsys)[1] == "válido\n"
    monkeypatch.setenv("PYBRDOCS_LANG", "pt")
    assert run(["--lang", "EN", "cpf", "validar", VALID_CPF], capsys)[1] == "valid\n"


def test_empty_env_var_means_default(capsys, monkeypatch):
    monkeypatch.setenv("PYBRDOCS_LANG", "")
    assert run(["cpf", "validar", VALID_CPF], capsys)[1] == "válido\n"


@pytest.mark.parametrize("argv", [["--lang", "fr", "cpf", "validar", "1"], ["--lang"]])
def test_invalid_lang_flag_exits_2_in_both_languages(argv, capsys):
    with pytest.raises(SystemExit) as info:
        _cli.main(argv)
    assert info.value.code == 2
    assert "pybrdocs: " in capsys.readouterr().err


def test_invalid_lang_message_is_bilingual_and_does_not_echo(capsys):
    with pytest.raises(SystemExit) as info:
        _cli.main(["--lang", "zz-secret", "cpf", "validar", "1"])
    assert info.value.code == 2
    err = capsys.readouterr().err
    assert "pt ou en" in err and "pt or en" in err and "zz-secret" not in err


def test_invalid_env_var_exits_2(capsys, monkeypatch):
    monkeypatch.setenv("PYBRDOCS_LANG", "klingon")
    with pytest.raises(SystemExit) as info:
        _cli.main(["cpf", "validar", VALID_CPF])
    assert info.value.code == 2
    assert "klingon" not in capsys.readouterr().err


def test_english_help(capsys):
    with pytest.raises(SystemExit) as info:
        _cli.main(["--lang", "en", "--help"])
    assert info.value.code == 0
    out = capsys.readouterr().out
    assert "exit codes" in out and "show this help" in out
    assert "mostra esta ajuda" not in out


def test_help_language_from_env_var(capsys, monkeypatch):
    monkeypatch.setenv("PYBRDOCS_LANG", "en")
    with pytest.raises(SystemExit):
        _cli.main(["-h"])
    assert "show this help" in capsys.readouterr().out


@pytest.mark.parametrize(
    "argv",
    [
        ["--lang", "en", "cpf", "generate", "123"],
        ["--lang", "en", "cep", "generate"],
        ["--lang", "en", "cpf", "generate", "--alphanumeric"],
        ["--lang", "en", "cpf", "generate", "--count", "0"],
        ["--lang", "en", "cpf", "validate", "--mask", VALID_CPF],
        ["--lang", "en", "cpf", "format", "--quiet", VALID_CPF],
    ],
)
def test_english_usage_errors_exit_2(argv, capsys):
    with pytest.raises(SystemExit) as info:
        _cli.main(argv)
    assert info.value.code == 2
    err = capsys.readouterr().err
    assert "pybrdocs: error: " in err
    assert "erro:" not in err


def test_lang_flag_works_after_the_values(capsys):
    assert run(["cpf", "validar", VALID_CPF, "--lang", "en"], capsys)[1] == "valid\n"


def test_python_dash_m_english_and_env():
    result = _module("--lang", "en", "cpf", "validate", VALID_CPF)
    assert (result.returncode, result.stdout) == (0, "valid\n")
    assert _module("--lang", "xx").returncode == 2


# --- inscrição estadual (ADR 0028) -------------------------------------------

from pybrdocs import inscricao_estadual as ie  # noqa: E402

IE_SP = ie.generate(rng=random.Random(1), uf="SP")


@pytest.mark.parametrize("uf", ie.SUPPORTED_UFS)
def test_ie_roundtrips_in_every_uf(uf, capsys):
    code, out, _ = run(
        ["inscricao_estadual", "gerar", "--uf", uf, "--semente", "3"], capsys
    )
    assert code == 0
    number = out.strip()
    assert run(["inscricao_estadual", "validar", "--uf", uf, number], capsys) == (
        0,
        "válido\n",
        "",
    )
    formatted = run(["inscricao_estadual", "formatar", "--uf", uf, number], capsys)
    assert formatted == (0, ie.format(number, uf=uf) + "\n", "")


def test_ie_uf_is_case_insensitive_and_hyphen_name_works(capsys):
    assert run(["inscricao-estadual", "validar", "--uf", "sp", IE_SP], capsys)[0] == 0
    assert run(["INSCRICAO_ESTADUAL", "validar", "--uf", " Sp ", IE_SP], capsys)[0] == 0


def test_ie_valid_in_one_uf_is_not_valid_in_another(capsys):
    code, out, err = run(["inscricao_estadual", "validar", "--uf", "RS", IE_SP], capsys)
    assert code == 1
    assert out.startswith("inválido: ")
    assert IE_SP not in out + err


def test_ie_invalid_value_exit_1_without_echo(capsys):
    code, out, err = run(
        ["inscricao_estadual", "formatar", "--uf", "SP", "123"], capsys
    )
    assert code == 1
    assert err.startswith("valor 1: ")
    assert "123" not in err.replace("valor 1", "")
    assert out == ""


def test_ie_generate_masked_and_count(capsys):
    code, out, _ = run(
        [
            "inscricao_estadual",
            "gerar",
            "--uf",
            "MG",
            "-n",
            "2",
            "--mascara",
            "--semente",
            "5",
        ],
        capsys,
    )
    assert code == 0
    lines = out.splitlines()
    assert len(lines) == 2
    assert all(ie.is_valid(line, uf="MG") and "." in line for line in lines)


def test_ie_from_stdin(capsys, monkeypatch):
    code, out, _ = run(
        ["inscricao_estadual", "validar", "--uf", "SP"],
        capsys,
        stdin=f"{IE_SP}\n1\n",
        monkeypatch=monkeypatch,
    )
    assert code == 1
    assert out.splitlines()[0] == "válido"
    assert out.splitlines()[1].startswith("inválido: ")


def test_ie_quiet(capsys):
    assert run(
        ["inscricao_estadual", "validar", "-q", "--uf", "SP", IE_SP], capsys
    ) == (0, "", "")


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        (["inscricao_estadual", "validar", IE_SP], "exige --uf"),
        (["inscricao_estadual", "gerar"], "exige --uf"),
        (
            ["inscricao_estadual", "validar", "--uf", "XX", IE_SP],
            "UF sem regra suportada",
        ),
        (
            ["inscricao_estadual", "validar", "--uf", "", IE_SP],
            "UF sem regra suportada",
        ),
        (
            ["cpf", "validar", "--uf", "SP", VALID_CPF],
            "--uf só vale em inscricao_estadual",
        ),
        (["cpf", "gerar", "--uf", "SP"], "--uf só vale em inscricao_estadual"),
        (
            ["inscricao_estadual", "gerar", "--uf", "SP", "--alfanumerico"],
            "só vale para o cnpj",
        ),
    ],
)
def test_ie_usage_errors_exit_2_in_portuguese(argv, message, capsys):
    with pytest.raises(SystemExit) as info:
        _cli.main(argv)
    assert info.value.code == 2
    err = capsys.readouterr().err
    assert message in err
    assert "pybrdocs: erro: " in err
    assert IE_SP not in err and "XX" not in err.split("suportadas são")[0]


def test_ie_unknown_uf_lists_the_supported_ones(capsys):
    with pytest.raises(SystemExit):
        _cli.main(["inscricao_estadual", "validar", "--uf", "ZZ", "1"])
    err = capsys.readouterr().err
    assert all(uf in err for uf in ie.SUPPORTED_UFS)
    assert "ZZ" not in err.split("suportadas são")[0].replace("usage", "")


def test_ie_in_english(capsys):
    argv = ["--lang", "en", "inscricao_estadual"]
    assert run([*argv, "validate", "--state", "sp", IE_SP], capsys) == (
        0,
        "valid\n",
        "",
    )
    code, out, _ = run([*argv, "validate", "--uf", "SP", "1"], capsys)
    assert (code, out) == (1, "invalid: wrong length\n")
    code, out, _ = run(
        [*argv, "generate", "--state", "RS", "--seed", "2", "--mask"], capsys
    )
    assert code == 0 and ie.is_valid(out.strip(), uf="RS")
    with pytest.raises(SystemExit) as info:
        _cli.main([*argv, "validate", IE_SP])
    assert info.value.code == 2
    err = capsys.readouterr().err
    assert "pybrdocs: error: inscricao_estadual requires --uf" in err
    with pytest.raises(SystemExit):
        _cli.main(["--lang", "en", "inscricao_estadual", "validate", "--uf", "ZZ", "1"])
    assert "state without a supported rule" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        _cli.main(["--lang", "en", "cpf", "validate", "--uf", "SP", VALID_CPF])
    assert "--uf only applies to inscricao_estadual" in capsys.readouterr().err


def test_ie_help_mentions_the_source_gaps(capsys):
    for lang, needle in (("pt", "lacunas"), ("en", "gaps")):
        with pytest.raises(SystemExit):
            _cli.main(["--lang", lang, "--help"])
        assert needle in capsys.readouterr().out


def test_ie_as_a_subprocess():
    result = _module("inscricao_estadual", "validar", "--uf", "SP", IE_SP)
    assert (result.returncode, result.stdout) == (0, "válido\n")


# --- dias úteis (ADR 0029) -----------------------------------------------------
# Só datas de exemplo, sem dados pessoais.


@pytest.mark.parametrize(
    ("argv", "code", "out"),
    [
        (["dias_uteis", "verificar", "2026-04-02"], 0, "dia útil\n"),
        (["dias_uteis", "verificar", "2026-04-03"], 1, "não é dia útil\n"),  # Paixão
        (["dias_uteis", "verificar", "2026-04-04"], 1, "não é dia útil\n"),  # sábado
        (["dias_uteis", "verificar", "2026-07-09"], 0, "dia útil\n"),  # só em SP
        (
            ["dias_uteis", "verificar", "--uf", "sp", "2026-07-09"],
            1,
            "não é dia útil\n",
        ),
        (["dias_uteis", "verificar", "2026-06-04"], 0, "dia útil\n"),  # Corpus
        (["dias_uteis", "verificar", "--facultativos", "2026-06-04"], 1, None),
        (["dias_uteis", "proximo", "2026-04-02"], 0, "2026-04-06\n"),
        (["dias_uteis", "proximo", "2026-12-24"], 0, "2026-12-28\n"),
        (["dias_uteis", "proximo", "--facultativos", "2026-06-03"], 0, "2026-06-05\n"),
        (["dias_uteis", "somar", "--dias", "5", "2026-04-02"], 0, "2026-04-10\n"),
        (["dias_uteis", "somar", "--dias", "-1", "2026-04-06"], 0, "2026-04-02\n"),
        (["dias_uteis", "somar", "--dias", "0", "2026-04-04"], 0, "2026-04-04\n"),
        (["dias_uteis", "contar", "2026-04-01", "2026-05-01"], 0, "20\n"),
        (["dias_uteis", "contar", "2026-04-06", "2026-04-06"], 0, "0\n"),
        (["dias_uteis", "contar", "2026-02-01", "2026-03-01"], 0, "20\n"),
        (
            ["dias_uteis", "contar", "--optional-days", "2026-02-01", "2026-03-01"],
            0,
            "18\n",
        ),
        (["dias-uteis", "VERIFICAR", "2026-04-02"], 0, "dia útil\n"),
    ],
)
def test_business_days_commands(argv, code, out, capsys):
    got_code, got_out, err = run(argv, capsys)
    assert (got_code, err) == (code, "")
    if out is not None:
        assert got_out == out


def test_business_days_state_holidays_are_not_national(capsys):
    # 9 de julho (SP) e 20 de novembro (nacional desde 2024) mudam o resultado.
    assert run(["dias_uteis", "somar", "--dias", "1", "2026-07-08"], capsys)[1] == (
        "2026-07-09\n"
    )
    assert run(
        ["dias_uteis", "somar", "--dias", "1", "--uf", "SP", "2026-07-08"], capsys
    )[1] == ("2026-07-10\n")


def test_business_days_many_dates_and_exit_1_if_any_is_off(capsys):
    code, out, err = run(
        ["dias_uteis", "verificar", "2026-04-02", "2026-04-03", "2026-04-06"], capsys
    )
    assert (code, err) == (1, "")
    assert out == "dia útil\nnão é dia útil\ndia útil\n"


def test_business_days_check_quiet(capsys):
    assert run(["dias_uteis", "verificar", "-q", "2026-04-02"], capsys) == (0, "", "")
    assert run(["dias_uteis", "verificar", "-q", "2026-04-03"], capsys) == (1, "", "")


def test_business_days_from_stdin(capsys, monkeypatch):
    code, out, _ = run(
        ["dias_uteis", "proximo"], capsys, "2026-04-02\r\n2026-04-03\n", monkeypatch
    )
    assert (code, out) == (0, "2026-04-06\n2026-04-06\n")


@pytest.mark.parametrize(
    ("value", "reason"),
    [
        ("2026-02-30", "data inválida; use AAAA-MM-DD."),
        ("2026-13-01", "data inválida; use AAAA-MM-DD."),
        ("26-04-02", "data inválida; use AAAA-MM-DD."),
        ("2026/04/02", "data inválida; use AAAA-MM-DD."),
        ("20260402", "data inválida; use AAAA-MM-DD."),
        ("2026-4-2", "data inválida; use AAAA-MM-DD."),
        (
            "\uff12\uff10\uff12\uff16-04-02",
            "data inválida; use AAAA-MM-DD.",
        ),  # dígitos largos
        ("2026-04-0²", "data inválida; use AAAA-MM-DD."),
        ("abc", "data inválida; use AAAA-MM-DD."),
        ("", "data inválida; use AAAA-MM-DD."),
        ("1" * 100, "data inválida; use AAAA-MM-DD."),
        ("2002-12-31", "ano fora do intervalo suportado (2003 a 9999)."),
        ("0000-01-01", "ano fora do intervalo suportado (2003 a 9999)."),
    ],
)
def test_business_days_bad_date_exits_2_without_echoing(value, reason, capsys):
    code, out, err = run(["dias_uteis", "verificar", "2026-04-02", value], capsys)
    assert code == 2
    assert out == "dia útil\n"
    assert err == f"valor 2: {reason}\n"
    assert value == "" or value not in err


def test_business_days_bad_date_beats_a_non_business_day(capsys):
    code, _, _ = run(["dias_uteis", "verificar", "2026-04-03", "x"], capsys)
    assert code == 2


@pytest.mark.parametrize(
    "argv",
    [
        ["dias_uteis", "proximo", "9999-12-31"],
        ["dias_uteis", "somar", "--dias", "-1", "2003-01-02"],
        ["dias_uteis", "somar", "--dias", "10000", "9999-01-01"],
    ],
)
def test_business_days_result_out_of_range_exits_2(argv, capsys):
    code, out, err = run(argv, capsys)
    assert (code, out) == (2, "")
    assert err == "valor 1: resultado fora do intervalo de anos suportado.\n"


def test_business_days_limit_is_the_library_limit(capsys):
    from pybrdocs import dias_uteis

    assert _cli._MAX_BUSINESS_DAYS == dias_uteis._MAX_DAYS
    code, out, _ = run(["dias_uteis", "somar", "--dias", "10000", "2026-01-02"], capsys)
    assert code == 0 and out.startswith("2065-")
    code, out, _ = run(
        ["dias_uteis", "somar", "--dias", "-10000", "2065-06-17"], capsys
    )
    assert (code, out) == (0, "2025-12-31\n")


def test_business_days_count_errors(capsys):
    code, out, err = run(["dias_uteis", "contar", "2026-05-01", "2026-04-01"], capsys)
    assert (code, out) == (2, "")
    assert err == "o fim não pode ser antes do início.\n"
    code, _, err = run(["dias_uteis", "contar", "2026-04-01", "x"], capsys)
    assert (code, err) == (2, "valor 2: data inválida; use AAAA-MM-DD.\n")
    code, _, err = run(["dias_uteis", "contar", "2002-01-01", "2026-04-01"], capsys)
    assert (code, err) == (
        2,
        "valor 1: ano fora do intervalo suportado (2003 a 9999).\n",
    )


@pytest.mark.parametrize(
    "argv",
    [
        ["dias_uteis", "validar", "2026-04-02"],
        ["dias_uteis", "formatar", "2026-04-02"],
        ["dias_uteis", "gerar"],
        ["cpf", "verificar", VALID_CPF],
        ["cpf", "somar", VALID_CPF],
        ["dias_uteis", "somar", "2026-04-02"],  # falta --dias
        ["dias_uteis", "somar", "--dias", "10001", "2026-04-02"],
        ["dias_uteis", "somar", "--dias", "-10001", "2026-04-02"],
        ["dias_uteis", "somar", "--dias", "x", "2026-04-02"],
        ["dias_uteis", "verificar", "--dias", "1", "2026-04-02"],
        ["cpf", "validar", "--dias", "1", VALID_CPF],
        ["cpf", "validar", "--facultativos", VALID_CPF],
        ["dias_uteis", "contar", "2026-04-01"],
        ["dias_uteis", "contar", "2026-04-01", "2026-05-01", "2026-06-01"],
        ["dias_uteis", "contar"],
        ["dias_uteis", "proximo", "--uf", "XX", "2026-04-02"],
        ["dias_uteis", "proximo", "--uf", "PR", "2026-04-02"],  # sem feriados modelados
        ["dias_uteis", "proximo", "--semente", "1", "2026-04-02"],
        ["dias_uteis", "proximo", "-q", "2026-04-02"],
        ["dias_uteis", "proximo", "--mascara", "2026-04-02"],
        ["cpf", "validar", "--uf", "SP", VALID_CPF],
    ],
)
def test_business_days_usage_errors_exit_2(argv, capsys):
    with pytest.raises(SystemExit) as info:
        _cli.main(argv)
    assert info.value.code == 2
    err = capsys.readouterr().err
    assert "pybrdocs: erro: " in err and "XX" not in err


def test_business_days_unknown_uf_lists_the_supported_ones(capsys):
    from pybrdocs.feriados import SUPPORTED_UFS

    with pytest.raises(SystemExit):
        _cli.main(["dias_uteis", "verificar", "--uf", "zz-secret", "2026-04-02"])
    err = capsys.readouterr().err
    assert ", ".join(SUPPORTED_UFS) in err and "zz-secret" not in err


def test_business_days_every_supported_uf_works(capsys):
    from pybrdocs.feriados import SUPPORTED_UFS

    for uf in SUPPORTED_UFS:
        assert run(["dias_uteis", "verificar", "--uf", uf, "2026-04-02"], capsys)[
            0
        ] in {
            0,
            1,
        }


def test_business_days_english(capsys):
    cases = [
        (["check", "2026-04-02"], (0, "business day\n", "")),
        (["check", "2026-04-03"], (1, "not a business day\n", "")),
        (["next", "2026-04-02"], (0, "2026-04-06\n", "")),
        (["add", "--days", "5", "2026-04-02"], (0, "2026-04-10\n", "")),
        (["count", "2026-04-01", "2026-05-01"], (0, "20\n", "")),
        (
            ["count", "--optional-days", "2026-02-01", "2026-03-01"],
            (0, "18\n", ""),
        ),
        (["check", "--state", "sp", "2026-07-09"], (1, "not a business day\n", "")),
        (
            ["check", "2026-04-02", "x"],
            (2, "business day\n", "value 2: invalid date; use YYYY-MM-DD.\n"),
        ),
        (
            ["count", "2026-05-01", "2026-04-01"],
            (2, "", "the end cannot be before the start.\n"),
        ),
        (
            ["next", "9999-12-31"],
            (2, "", "value 1: result outside the supported range of years.\n"),
        ),
        (
            ["check", "2002-01-01"],
            (2, "", "value 1: year outside the supported range (2003 to 9999).\n"),
        ),
    ]
    for argv, expected in cases:
        assert run(["--lang", "en", "dias_uteis", *argv], capsys) == expected


def test_business_days_english_usage_errors(capsys):
    for argv in (
        ["dias_uteis", "validate", "2026-04-02"],
        ["cpf", "check", VALID_CPF],
        ["dias_uteis", "add", "2026-04-02"],
        ["dias_uteis", "count", "2026-04-02"],
        ["dias_uteis", "check", "--days", "1", "2026-04-02"],
        ["cpf", "validate", "--optional-days", VALID_CPF],
    ):
        with pytest.raises(SystemExit) as info:
            _cli.main(["--lang", "en", *argv])
        assert info.value.code == 2
        assert "pybrdocs: error: " in capsys.readouterr().err


def test_business_days_help_mentions_the_group(capsys):
    for lang, word in (("pt", "proximo"), ("en", "business days")):
        with pytest.raises(SystemExit):
            _cli.main(["--lang", lang, "--help"])
        out = capsys.readouterr().out
        assert word in out and "dias_uteis" in out and "--facultativos" in out


def test_business_days_python_dash_m():
    ok = _module("dias_uteis", "somar", "--dias", "5", "2026-04-02")
    assert (ok.returncode, ok.stdout) == (0, "2026-04-10\n")
    assert _module("dias_uteis", "verificar", "2026-04-03").returncode == 1
    assert _module("dias_uteis", "verificar", "x").returncode == 2


def test_other_documents_do_not_load_holidays_or_business_days():
    result = subprocess.run(
        [
            sys.executable,
            "-I",
            "-c",
            "import sys; from pybrdocs import _cli; _cli.main(['cpf','validar','1']);"
            "print(sorted(m for m in sys.modules if m.rsplit('.',1)[-1] in "
            "{'feriados','dias_uteis'}))",
        ],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.stdout.strip().endswith("[]")


# --- mascara mascarar e extrair achar (ADR 0035) ---------------------------

TEXT_WITH_DOCS = f"CPF {VALID_CPF}, CNPJ {VALID_CNPJ} e CEP 01001-000."


def _cpf_masked(value):
    digits = "".join(ch for ch in value if ch.isdigit())
    return f"***.{digits[3:6]}.{digits[6:9]}-**"


def test_mask_command_masks_cpf_and_cnpj(capsys):
    code, out, err = run(["mascara", "mascarar", VALID_CPF, VALID_CNPJ], capsys)
    assert (code, err) == (0, "")
    assert out.splitlines() == [_cpf_masked(VALID_CPF), "**.***.345/01DE-**"]


def test_mask_command_english_alias_and_group(capsys):
    code, out, _ = run(["--lang", "en", "mascara", "mask", VALID_CPF], capsys)
    assert (code, out) == (0, _cpf_masked(VALID_CPF) + "\n")


def test_mask_command_reads_stdin(capsys, monkeypatch):
    code, out, _ = run(["mascara", "mascarar"], capsys, f"{VALID_CPF}\n", monkeypatch)
    assert (code, out) == (0, _cpf_masked(VALID_CPF) + "\n")


@pytest.mark.parametrize(
    ("lang", "reason"), [("pt", "11 dígitos"), ("en", "wrong length")]
)
def test_mask_command_refused_value_exits_1_without_echo(lang, reason, capsys):
    bad = "98765"
    code, out, err = run(["--lang", lang, "mascara", "mascarar", bad], capsys)
    assert (code, out) == (1, "")
    assert err.startswith(("valor 1: ", "value 1: ")) and reason in err
    assert bad not in err


def test_mask_command_refuses_already_masked_value(capsys):
    code, out, err = run(["mascara", "mascarar", "***.813.998-**"], capsys)
    assert (code, out) == (1, "")
    assert "813" not in err


def test_find_command_plain_output(capsys):
    code, out, err = run(["extrair", "achar", TEXT_WITH_DOCS], capsys)
    assert (code, err) == (0, "")
    rows = [line.split("\t") for line in out.splitlines()]
    assert [r[0] for r in rows] == ["cpf", "cnpj", "cep"]
    assert rows[0][1] == VALID_CPF
    start, end = int(rows[0][2]), int(rows[0][3])
    assert TEXT_WITH_DOCS[start:end] == VALID_CPF


def test_find_command_joins_arguments_with_a_space(capsys):
    code, out, _ = run(["extrair", "find", "CEP", "01001-000"], capsys)
    assert code == 0
    assert out == "cep\t01001-000\t4\t13\n"


def test_find_command_json(capsys):
    code, out, _ = run(
        ["--lang", "en", "extrair", "find", "--json", TEXT_WITH_DOCS], capsys
    )
    assert code == 0
    data = json.loads(out)
    assert [item["kind"] for item in data] == ["cpf", "cnpj", "cep"]
    assert set(data[0]) == {"kind", "value", "start", "end"}
    assert TEXT_WITH_DOCS[data[1]["start"] : data[1]["end"]] == data[1]["value"]


def test_find_command_mask_hides_cpf_and_cnpj_but_not_cep(capsys):
    code, out, _ = run(
        ["extrair", "achar", "--mascara", "--json", TEXT_WITH_DOCS], capsys
    )
    assert code == 0
    values = [item["value"] for item in json.loads(out)]
    assert values == [_cpf_masked(VALID_CPF), "**.***.345/01DE-**", "01001-000"]
    assert VALID_CPF not in out


def test_find_command_nothing_found_exits_1(capsys):
    assert run(["extrair", "achar", "sem documentos"], capsys) == (1, "", "")
    code, out, _ = run(["extrair", "achar", "--json", "nada"], capsys)
    assert (code, out) == (1, "[]\n")


def test_find_command_quiet(capsys):
    assert run(["extrair", "achar", "-q", TEXT_WITH_DOCS], capsys) == (0, "", "")
    assert run(["extrair", "achar", "-q", "nada"], capsys) == (1, "", "")


def test_find_command_reads_stdin_with_and_without_dash(capsys, monkeypatch):
    for argv in (["extrair", "achar"], ["extrair", "achar", "-"]):
        code, out, _ = run(argv, capsys, TEXT_WITH_DOCS + "\n", monkeypatch)
        assert code == 0
        assert out.count("\n") == 3


def test_find_command_reads_file(capsys, tmp_path):
    path = tmp_path / "obs.txt"
    path.write_text(f"linha 1\nCPF {VALID_CPF}\n", encoding="utf-8")
    code, out, _ = run(["extrair", "achar", "--file", str(path)], capsys)
    assert code == 0
    assert out.startswith(f"cpf\t{VALID_CPF}\t12\t")


def test_find_command_file_dash_means_stdin(capsys, monkeypatch):
    code, out, _ = run(
        ["extrair", "achar", "--arquivo", "-"], capsys, TEXT_WITH_DOCS, monkeypatch
    )
    assert code == 0 and out.count("\n") == 3


def test_find_command_unreadable_file_exits_2_without_the_path(capsys, tmp_path):
    missing = tmp_path / "segredo-nao-existe.txt"
    code, out, err = run(["extrair", "achar", "--arquivo", str(missing)], capsys)
    assert (code, out) == (2, "")
    assert err == "não foi possível ler o arquivo.\n"
    code, out, err = run(
        ["--lang", "en", "extrair", "find", "--file", str(missing)], capsys
    )
    assert (code, out, err) == (2, "", "could not read the file.\n")


@pytest.mark.parametrize("lang", ["pt", "en"])
def test_find_command_text_too_long_exits_2(lang, capsys, tmp_path):
    from pybrdocs.extrair import MAX_TEXT_LENGTH

    path = tmp_path / "grande.txt"
    path.write_text("a" * (MAX_TEXT_LENGTH + 1), encoding="utf-8")
    code, out, err = run(
        ["--lang", lang, "extrair", "achar", "--arquivo", str(path)], capsys
    )
    assert (code, out) == (2, "")
    assert str(MAX_TEXT_LENGTH) in err


def test_find_command_text_at_the_limit_is_accepted(capsys, tmp_path):
    from pybrdocs.extrair import MAX_TEXT_LENGTH

    path = tmp_path / "limite.txt"
    path.write_text(
        "a" * (MAX_TEXT_LENGTH - len(VALID_CPF) - 1) + " " + VALID_CPF, encoding="utf-8"
    )
    assert len(path.read_text(encoding="utf-8")) == MAX_TEXT_LENGTH
    code, out, _ = run(["extrair", "achar", "--arquivo", str(path)], capsys)
    assert code == 0 and VALID_CPF in out


def test_find_command_invalid_utf8_file_does_not_crash(capsys, tmp_path):
    path = tmp_path / "bin.txt"
    path.write_bytes(b"\xff\xfe " + VALID_CPF.encode() + b" \xff")
    code, out, _ = run(["extrair", "achar", "--arquivo", str(path)], capsys)
    assert code == 0 and VALID_CPF in out


@pytest.mark.parametrize(
    "argv",
    [
        ["mascara", "validar", "1"],
        ["extrair", "validar", "1"],
        ["cpf", "mascarar", "1"],
        ["cpf", "achar", "1"],
        ["extrair", "achar", "--arquivo", "x", "texto"],
        ["cpf", "validar", "--json", "1"],
        ["cpf", "validar", "--arquivo", "x"],
        ["mascara", "mascarar", "--mascara", "1"],
        ["mascara", "mascarar", "-q", "1"],
        ["extrair", "achar", "--semente", "1", "x"],
        ["extrair", "achar", "--uf", "SP", "x"],
    ],
)
def test_new_groups_misuse_exits_2(argv, capsys):
    with pytest.raises(SystemExit) as info:
        _cli.main(argv)
    assert info.value.code == 2
    capsys.readouterr()


def test_new_groups_appear_in_help_in_both_languages(capsys):
    for lang, word in (("pt", "mascarar"), ("en", "mask")):
        with pytest.raises(SystemExit):
            _cli.main(["--lang", lang, "--help"])
        out = capsys.readouterr().out
        assert word in out and "extrair" in out and "--json" in out


def test_stdin_for_find_is_read_once_not_per_line(capsys, monkeypatch):
    text = f"{VALID_CPF}\n{VALID_CPF}\n"
    code, out, _ = run(["extrair", "achar"], capsys, text, monkeypatch)
    assert code == 0 and out.count("cpf\t") == 2


def test_find_command_file_is_read_as_utf8(capsys, tmp_path):
    path = tmp_path / "acentos.txt"
    path.write_bytes(f"ação: {VALID_CPF}".encode())
    code, out, _ = run(["extrair", "achar", "--arquivo", str(path)], capsys)
    assert (code, out) == (0, f"cpf\t{VALID_CPF}\t6\t17\n")


# --- Boleto e Pix (ADR 0038) ---------------------------------------------

BOLETO_LINHA = "10499.00127 00200.001287 70000.000128 1 10990000016000"  # Caixa
BOLETO_BARRAS = "10491109900000160009001200200001287000000012"
PIX_ESTATICO = (  # exemplo do Manual de Padrões para Iniciação do Pix (CRC 1D3D)
    "00020126580014br.gov.bcb.pix0136123e4567-e12b-12d1-a456-426655440000"
    "5204000053039865802BR5913Fulano de Tal6008BRASILIA62070503***63041D3D"
)


def test_boleto_parse_line_and_reference(capsys):
    argv = ["boleto", "interpretar", "--referencia", "2026-12-18", BOLETO_LINHA]
    assert run(argv, capsys) == (0, "104\t9\t160.00\t2025-06-01\n", "")
    argv = ["boleto", "interpretar", "--referencia", "2000-10-01", BOLETO_LINHA]
    assert run(argv, capsys) == (0, "104\t9\t160.00\t2000-10-10\n", "")


def test_boleto_parse_barcode_equals_line(capsys):
    base = ["boleto", "interpretar", "--referencia", "2026-12-18"]
    assert run([*base, BOLETO_BARRAS], capsys) == run([*base, BOLETO_LINHA], capsys)


def test_boleto_parse_defaults_to_today(capsys, monkeypatch):
    import datetime

    class FakeDate(datetime.date):
        @classmethod
        def today(cls):
            return cls(2000, 10, 1)

    monkeypatch.setattr(_cli, "date", FakeDate)
    code, out, _ = run(["boleto", "interpretar", BOLETO_LINHA], capsys)
    assert (code, out) == (0, "104\t9\t160.00\t2000-10-10\n")


def test_boleto_parse_json_english_aliases(capsys):
    argv = [
        "--lang", "en", "boleto", "parse", "--json", "--reference", "2026-12-18",
        BOLETO_LINHA,
    ]  # fmt: skip
    code, out, _ = run(argv, capsys)
    assert code == 0
    assert json.loads(out) == {
        "bank": "104",
        "currency": "9",
        "amount": "160.00",
        "due_date": "2025-06-01",
    }


def test_boleto_parse_without_amount_and_due_date(capsys):
    # Linha digitável de 47 dígitos com valor e fator zerados (DVs recalculados).
    from pybrdocs import boleto

    digits = "1049" + "0" + "0000" + "0000000000" + "0" * 25
    digits = digits[:4] + str(boleto._mod11(digits[:4] + digits[5:])) + digits[5:]
    assert boleto.is_valid(digits)
    base = ["boleto", "interpretar", "--referencia", "2026-12-18"]
    assert run([*base, digits], capsys) == (0, "104\t9\t\t\n", "")
    _, out, _ = run([*base, "--json", digits], capsys)
    assert json.loads(out)["amount"] is None
    assert json.loads(out)["due_date"] is None


def test_boleto_parse_invalid_exit_1_without_the_value(capsys):
    bad = BOLETO_LINHA[:-1] + "1"
    argv = ["boleto", "interpretar", "--referencia", "2026-12-18", bad, BOLETO_LINHA]
    code, out, err = run(argv, capsys)
    assert code == 1
    assert out == "104\t9\t160.00\t2025-06-01\n"
    assert err.startswith("valor 1: ")
    assert bad not in err and BOLETO_LINHA[:5] not in err


def test_boleto_parse_from_stdin(capsys, monkeypatch):
    argv = ["boleto", "interpretar", "--referencia", "2026-12-18"]
    code, out, _ = run(argv, capsys, f"{BOLETO_LINHA}\n{BOLETO_BARRAS}\n", monkeypatch)
    assert (code, out.count("\t2025-06-01")) == (0, 2)


@pytest.mark.parametrize(
    "argv",
    [
        ["boleto", "interpretar", "--referencia", "18/12/2026", BOLETO_LINHA],
        ["boleto", "interpretar", "--referencia", "0000-01-01", BOLETO_LINHA],
        ["boleto", "interpretar", "-q", BOLETO_LINHA],
        ["boleto", "interpretar", "--mascara", BOLETO_LINHA],
        ["boleto", "interpretar", "--arquivo", "x", BOLETO_LINHA],
        ["cpf", "interpretar", VALID_CPF],
        ["pix_copia_e_cola", "interpretar", PIX_ESTATICO],
        ["boleto", "validar", "--referencia", "2026-12-18", BOLETO_LINHA],
        ["cpf", "validar", "--json", VALID_CPF],
        ["boleto", "formatar", "--json", BOLETO_LINHA],
    ],
)
def test_boleto_parse_misuse_exits_2(argv, capsys):
    with pytest.raises(SystemExit) as info:
        _cli.main(argv)
    assert info.value.code == 2
    capsys.readouterr()


def test_pix_validate_valid_and_invalid(capsys):
    assert run(["pix_copia_e_cola", "validar", PIX_ESTATICO], capsys) == (
        0,
        "válido\n",
        "",
    )
    bad = PIX_ESTATICO[:-4] + "0000"
    code, out, err = run(["pix-copia-e-cola", "validar", bad], capsys)
    assert code == 1 and out.startswith("inválido: ") and err == ""
    assert bad not in out and "Fulano" not in out


def test_pix_validate_english_quiet_and_alias(capsys):
    argv = ["--lang", "en", "pix_copia_e_cola", "validate", "-q", PIX_ESTATICO]
    assert run(argv, capsys) == (0, "", "")
    bad = PIX_ESTATICO[:-4] + "0000"
    argv = ["--lang", "en", "pix_copia_e_cola", "validate", bad]
    assert run(argv, capsys)[1] == "invalid: wrong check digit\n"


def test_pix_validate_from_stdin_accepts_512_not_64(capsys, monkeypatch):
    assert len(PIX_ESTATICO) > 64  # passa do limite dos documentos, e vale aqui
    code, out, _ = run(
        ["pix_copia_e_cola", "validar"], capsys, PIX_ESTATICO + "\n", monkeypatch
    )
    assert (code, out) == (0, "válido\n")


def test_pix_validate_long_stdin_line_is_refused_and_discarded(capsys, monkeypatch):
    from pybrdocs.pix_copia_e_cola import MAX_PAYLOAD_LENGTH

    stdin = "a" * (MAX_PAYLOAD_LENGTH + 100) + "\n" + PIX_ESTATICO + "\n"
    code, out, _ = run(["pix_copia_e_cola", "validar"], capsys, stdin, monkeypatch)
    assert code == 1
    assert out.splitlines()[1] == "válido" and out.startswith("inválido")


def test_pix_validate_line_at_the_limit_is_read_whole(capsys, monkeypatch):
    from pybrdocs.pix_copia_e_cola import MAX_PAYLOAD_LENGTH

    line = "a" * MAX_PAYLOAD_LENGTH  # inválido, mas lido inteiro e não cortado
    argv = ["pix_copia_e_cola", "validar"]
    code, out, _ = run(argv, capsys, line + "\n", monkeypatch)
    assert code == 1 and "CRC" not in out and out.count("\n") == 1


@pytest.mark.parametrize("command", ["formatar", "gerar"])
def test_pix_only_has_validate(command, capsys):
    with pytest.raises(SystemExit) as info:
        _cli.main(["pix_copia_e_cola", command])
    assert info.value.code == 2
    assert "pix_copia_e_cola usa só" in capsys.readouterr().err


def test_boleto_and_pix_appear_in_help_in_both_languages(capsys):
    for lang, word in (("pt", "interpretar"), ("en", "parse")):
        with pytest.raises(SystemExit):
            _cli.main(["--lang", lang, "--help"])
        out = capsys.readouterr().out
        assert word in out and "pix_copia_e_cola" in out and "--referencia" in out


def test_boleto_rejects_command_from_another_group(capsys):
    # Mata o mutante da chave de mensagem do boleto em main (ADR 0038): um
    # comando de outro grupo deve dar erro de uso (2), não KeyError.
    with pytest.raises(SystemExit) as exit_info:
        _cli.main(["boleto", "achar", "x"])
    assert exit_info.value.code == 2
    assert "boleto" in capsys.readouterr().err


@pytest.mark.parametrize("length", [60, 61, 62, 63, 64])
def test_read_lines_keeps_lines_up_to_the_limit(length):
    # Linhas até o limite passam inteiras, com ou sem quebra no fim; só a que
    # passa do limite vira "x" * (limite + 1).
    line = "a" * length
    assert list(_cli._read_lines(io.StringIO(line + "\n"))) == [line]
    assert list(_cli._read_lines(io.StringIO(line))) == [line]
    assert list(_cli._read_lines(io.StringIO(line + "\r\n"))) == [line]


def test_read_lines_replaces_longer_lines_and_drops_the_rest():
    def read(text, **kwargs):
        return list(_cli._read_lines(io.StringIO(text), **kwargs))

    assert read("a" * 500 + "\nb\n") == ["x" * 65, "b"]
    assert read("a" * 67 + "\nb\n") == ["x" * 65, "b"]
    assert read("a" * 9 + "\nb\n", max_length=4) == ["x" * 5, "b"]


def test_default_read_lines_limit_is_still_64(capsys, monkeypatch):
    code, out, _ = run(["cpf", "validar"], capsys, "1" * 100 + "\n", monkeypatch)
    assert code == 1 and "64" in out


@pytest.mark.parametrize(
    ("lang", "argv", "message"),
    [
        ("pt", ["boleto", "interpretar", "--referencia", "x", "1"], "data inválida"),
        ("en", ["boleto", "parse", "--reference", "x", "1"], "invalid date"),
        (
            "pt",
            ["boleto", "validar", "--referencia", "2026-12-18", "1"],
            "--referencia",
        ),
        ("en", ["boleto", "validate", "--reference", "2026-12-18", "1"], "--reference"),
        ("pt", ["cpf", "validar", "--json", "1"], "--json só vale em 'achar' e"),
        ("en", ["cpf", "validate", "--json", "1"], "--json only applies to"),
        ("pt", ["cpf", "validar", "--arquivo", "x"], "--arquivo só vale em"),
        ("en", ["cpf", "validate", "--file", "x"], "--file only applies to"),
        ("pt", ["cpf", "interpretar", "1"], "cpf usa os comandos"),
        ("en", ["pix_copia_e_cola", "format", "1"], "uses only the command validate"),
    ],
)
def test_boleto_and_pix_usage_messages(lang, argv, message, capsys):
    with pytest.raises(SystemExit) as info:
        _cli.main(["--lang", lang, *argv])
    assert info.value.code == 2
    err = capsys.readouterr().err
    assert message in err and "None" not in err


@pytest.mark.parametrize(
    ("lang", "reason"),
    [("pt", "Boleto deve ter 44"), ("en", "wrong length")],
)
def test_boleto_parse_invalid_reason_in_both_languages(lang, reason, capsys):
    argv = ["--lang", lang, "boleto", "interpretar", "123"]
    code, _, err = run(argv, capsys)
    prefix = "valor 1: " if lang == "pt" else "value 1: "
    assert code == 1 and err.startswith(prefix) and reason in err


# --- Boleto de arrecadação (ADR 0042) ------------------------------------

ARRECADACAO_LINHA = "84670000000-9 10991042202-0 31231000000-4 00000054321-5"
ARRECADACAO_BARRAS = "84670000000109910422023123100000000000054321"
ARRECADACAO_DIGITOS = "846700000009109910422020312310000004000000543215"


def test_arrecadacao_validate_and_format(capsys):
    code, out, _ = run(
        ["boleto_arrecadacao", "validar", ARRECADACAO_LINHA, ARRECADACAO_BARRAS],
        capsys,
    )
    assert (code, out) == (0, "válido\nválido\n")
    code, out, _ = run(["boleto-arrecadacao", "formatar", ARRECADACAO_DIGITOS], capsys)
    assert (code, out) == (0, ARRECADACAO_LINHA + "\n")


def test_arrecadacao_validate_invalid_exit_1(capsys):
    bad = ARRECADACAO_LINHA[:-1] + "0"
    code, out, _ = run(["boleto_arrecadacao", "validar", bad], capsys)
    assert code == 1 and out.startswith("inválido: ") and bad not in out


def test_arrecadacao_parse_line_and_barcode(capsys):
    base = ["boleto_arrecadacao", "interpretar"]
    code, out, _ = run([*base, ARRECADACAO_LINHA], capsys)
    assert (code, out) == (0, "4\t6\t10.99\n")
    assert run([*base, ARRECADACAO_BARRAS], capsys)[1] == out


def test_arrecadacao_parse_json_english_alias(capsys):
    argv = ["--lang", "en", "boleto_arrecadacao", "parse", "--json"]
    code, out, _ = run([*argv, ARRECADACAO_BARRAS], capsys)
    assert code == 0
    assert json.loads(out) == {"segment": "4", "value_id": "6", "amount": "10.99"}


def test_arrecadacao_parse_without_amount(capsys):
    # Identificador 7: valor de referência, não em reais.
    barcode = "84770000000" + ARRECADACAO_BARRAS[11:]
    from pybrdocs import boleto_arrecadacao

    mod = boleto_arrecadacao._mod10
    barcode = barcode[:3] + str(mod(barcode[:3] + barcode[4:])) + barcode[4:]
    assert boleto_arrecadacao.is_valid(barcode)
    code, out, _ = run(["boleto_arrecadacao", "interpretar", barcode], capsys)
    assert (code, out) == (0, "4\t7\t\n")
    code, out, _ = run(["boleto_arrecadacao", "interpretar", "--json", barcode], capsys)
    assert json.loads(out)["amount"] is None


def test_arrecadacao_parse_invalid_exit_1_without_the_value(capsys):
    bad = ARRECADACAO_LINHA[:-1] + "0"
    code, out, err = run(
        ["boleto_arrecadacao", "interpretar", bad, ARRECADACAO_LINHA], capsys
    )
    assert code == 1 and out == "4\t6\t10.99\n"
    assert err.startswith("valor 1: ") and bad not in err


def test_arrecadacao_parse_from_stdin(capsys, monkeypatch):
    stdin = f"{ARRECADACAO_LINHA}\n{ARRECADACAO_BARRAS}\n"
    argv = ["boleto_arrecadacao", "interpretar"]
    code, out, _ = run(argv, capsys, stdin, monkeypatch)
    assert (code, out) == (0, "4\t6\t10.99\n" * 2)


@pytest.mark.parametrize(
    "argv",
    [
        ["boleto_arrecadacao", "gerar"],
        ["boleto_arrecadacao", "interpretar", "--referencia", "2026-12-18", "1"],
        ["boleto_arrecadacao", "interpretar", "-q", ARRECADACAO_LINHA],
        ["boleto_arrecadacao", "interpretar", "--mascara", ARRECADACAO_LINHA],
        ["boleto_arrecadacao", "validar", "--json", ARRECADACAO_LINHA],
    ],
)
def test_arrecadacao_misuse_exits_2(argv, capsys):
    with pytest.raises(SystemExit) as info:
        _cli.main(argv)
    assert info.value.code == 2


def test_arrecadacao_appears_in_help(capsys):
    for lang in ("pt", "en"):
        with pytest.raises(SystemExit):
            _cli.main(["--lang", lang, "--help"])
        assert "boleto_arrecadacao" in capsys.readouterr().out
