"""Compiler tests, in the order of the compiler phases.

Run from the project folder with:  python -m pytest tests
"""
from pathlib import Path

import pytest

from backend.compiler import compile_source

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
BALL = (EXAMPLES / "ball.ms").read_text(encoding="utf-8")
CIRCLE = "CREATE CIRCLE BALL AT (50, 100) RADIUS 20\n"


def compile_ok(source):
    result = compile_source(source)
    assert result.ok, result.error_report()
    return result


def first_error(source):
    result = compile_source(source)
    assert result.binary is None, "a rejected program must not produce a compiled file"
    return result.errors[0]


def code(result):
    return [str(instruction) for instruction in result.optimized_ir]


# ---------------------------------------------------------------- lexer
def test_tokens_of_a_move_statement():
    tokens = compile_source("MOVE BALL TO (250, 100) IN 2 SECONDS").tokens
    by_kind = {}
    for token in tokens:
        by_kind.setdefault(token.kind, []).append(token.lexeme)
    assert by_kind == {
        "keyword": ["MOVE", "TO", "IN"], "identifier": ["BALL"], "integer": ["250", "100", "2"],
        "punctuation": ["(", ",", ")"], "unit": ["SECONDS"], "eof": [""],
    }


def test_tokens_keep_their_position():
    token = compile_source("\n  WAIT 10 MS").tokens[2]
    assert (token.lexeme, token.span.line, token.span.column) == ("10", 2, 8)


def test_case_comments_blank_lines_and_windows_newlines_do_not_matter():
    relaxed = "# comment\r\n\r\n" + BALL.lower().replace("\n", "   # note\r\n\r\n")
    assert compile_ok(relaxed).binary == compile_ok(BALL).binary


@pytest.mark.parametrize("source, message", [
    ("WAIT 1 SECOND ;", "unexpected character ';'"),
    ("WAIT 1.5 SECONDS", "decimal numbers are not supported"),
    ('CREATE TEXT T AT (1, 1) SIZE 9 VALUE "oops', "missing its closing quote"),
    ("WAIT 99999999999999999999 MS", "too large"),
])
def test_lexical_errors(source, message):
    error = first_error(source)
    assert error.phase == "lexical" and message in error.message


# --------------------------------------------------------------- parser
def test_ast_of_a_move_statement():
    tree = compile_source("MOVE BALL TO (250, 100) IN 2 SECONDS").to_dict()["ast"][0]
    assert tree["label"] == "MOVE"
    assert [child["label"] for child in tree["children"]] == ["object: BALL", "target", "duration: 2 s"]
    assert [child["label"] for child in tree["children"][1]["children"]] == ["x: 250", "y: 100"]


@pytest.mark.parametrize("expression, value", [
    ("100 + 150", 250), ("2 + 3 * 4", 14), ("(2 + 3) * 4", 20), ("10 - 3 - 2", 5), ("-5 + 8", 3), ("-(2 - 5) * 2", 6),
])
def test_expression_precedence(expression, value):
    result = compile_ok(f"{CIRCLE}MOVE BALL TO ({expression}, 0) IN 1 SECOND")
    assert f"MOVE 1, {value}, 0, 1000" in code(result)


@pytest.mark.parametrize("source, message, line, column", [
    ("CREATE CIRCLE AT (1, 1) RADIUS 2", "'AT' is a reserved word", 1, 15),
    ("WAIT 1", "expected SECOND or SECONDS or MS, found end of file", 1, 7),
    ("\nJUMP BALL", "expected a statement", 2, 1),
    ("REPEAT 2 TIMES\nWAIT 1 SECOND", "missing its END", 1, 1),
    ("WAIT 1 SECOND\nEND", "END without a matching block", 2, 1),
    ("WAIT 1 SECOND WAIT 1 SECOND", "expected end of line", 1, 15),
])
def test_syntax_errors_have_a_location(source, message, line, column):
    error = first_error(source)
    assert error.phase == "syntax" and message in error.message
    assert (error.span.line, error.span.column) == (line, column)


def test_parser_recovers_and_reports_every_bad_line():
    errors = compile_source("MOVE\nWAIT 1 SECOND\nCOLOR\nREPEAT TIMES\nWAIT\nEND").errors
    assert [error.span.line for error in errors] == [1, 3, 4, 5]


def test_hostile_input_is_rejected_without_crashing():
    for source in ("WAIT " + "(" * 5000, "WAIT " + "-" * 5000 + "1 MS", "WAIT " + "1+" * 5000 + "1 MS",
                   "REPEAT 1 TIMES\n" * 5000, "\x00\ud800"):
        assert not compile_source(source).ok


# ------------------------------------------------------------- semantic
def test_diagnostic_text_matches_the_specification():
    report = compile_source(f"{CIRCLE}MOVE CAR TO (100, 100) IN 2 SECONDS").error_report()
    assert report == ("SEMANTIC ERROR\nLine 2, column 6: undefined object 'CAR'\n"
                      "MOVE CAR TO (100, 100) IN 2 SECONDS\n     ^^^")


@pytest.mark.parametrize("statement, message", [
    ("CREATE CIRCLE BALL AT (1, 1) RADIUS 1", "already created on line 1"),
    ("COLOR BALL PUCE", "unknown color 'PUCE'"),
    ("MOVE BALL TO (32768, 0) IN 1 SECOND", "x coordinate must be between -32768 and 32767"),
    ("MOVE BALL TO (0, -32769) IN 1 SECOND", "y coordinate must be between"),
    ("MOVE BALL TO (0, 0) IN -2 SECONDS", "duration must be between 1 and 65535 ms, got -2000 ms"),
    ("WAIT 0 MS", "duration must be between"),
    ("WAIT 66 SECONDS", "duration must be between"),
    ("CREATE CIRCLE C AT (1, 1) RADIUS 0", "radius must be between 1 and 65535"),
    ("REPEAT 0 TIMES\nEND", "repeat count must be between"),
    ("REPEAT 2 TIMES\nREPEAT 2 TIMES\nEND\nEND", "nested REPEAT is not allowed"),
    ("REPEAT 2 TIMES\nCREATE CIRCLE C AT (1, 1) RADIUS 1\nEND", "CREATE is not allowed inside a block"),
    ("REPEAT 10000 TIMES\nWAIT 1 SECOND\nEND", "the limit is 600 s"),
    ("PARALLEL\nMOVE BALL TO (1, 1) IN 1 SECOND\nMOVE BALL TO (2, 2) IN 1 SECOND\nEND", "changed by two parallel tracks"),
    ("TRACK\nEND", "TRACK is only allowed directly inside PARALLEL"),
    ("CALL JUMP()", "undefined function 'JUMP'"),
    ("DEFINE F()\nCALL F()\nEND\nCALL F()", "cannot call itself"),
    ("DEFINE F(A)\nEND\nCALL F()", "expects 1 argument(s), got 0"),
    ("DEFINE F(A)\nCOLOR A RED\nEND\nCALL F(5)", "expected an object"),
    ("WAIT BALL SECONDS", "'BALL' is not a number"),
])
def test_semantic_errors(statement, message):
    error = first_error(CIRCLE + statement)
    assert error.phase == "semantic" and message in error.message


def test_object_limit():
    lines = [f"CREATE CIRCLE C{i} AT (0, 0) RADIUS 1" for i in range(256)]
    assert compile_ok("\n".join(lines[:255])).symbols[-1].id == 255
    assert "more than 255 objects" in first_error("\n".join(lines)).message


def test_function_calls_cannot_explode_the_program():
    levels = [f"DEFINE F{i}()\nCALL F{i + 1}()\nCALL F{i + 1}()\nEND" for i in range(40)]
    source = "\n".join([*levels, "DEFINE F40()\nWAIT 1 MS\nEND", "CALL F0()"])
    assert "more than 10000 instructions" in first_error(source).message


# ------------------------------------------------------------------- IR
def test_symbol_table_palette_and_ir_of_the_sample():
    result = compile_ok(BALL)
    assert result.symbols[0].to_dict() == {
        "name": "BALL", "id": 1, "type": "Circle", "line": 1, "initial": "x=50; y=100; radius=20"}
    assert result.palette == [(255, 0, 0)]
    assert [str(i) for i in result.ir] == [
        "CREATE_CIRCLE 1, 50, 100, 20", "SET_COLOR 1, 0", "MOVE 1, 250, 100, 2000",
        "MOVE 1, 250, 200, 1000", "WAIT 1000", "END"]


def test_functions_are_expanded_with_their_arguments():
    result = compile_ok(CIRCLE + "DEFINE GO(WHO, PAINT, X)\nCOLOR WHO PAINT\nMOVE WHO TO (X * 2, 0) IN 1 SECOND\nEND\n"
                                 "CALL GO(BALL, RED, 5 + 5)\nCALL GO(BALL, BLUE, 30)")
    assert code(result)[1:5] == ["SET_COLOR 1, 0", "MOVE 1, 20, 0, 1000", "SET_COLOR 1, 1", "MOVE 1, 60, 0, 1000"]


# ------------------------------------------------------------ optimizer
@pytest.mark.parametrize("body, expected", [
    # constant folding
    ("MOVE BALL TO (100 + 150, 50 * 2) IN 2 SECONDS", ["MOVE 1, 250, 100, 2000"]),
    # an overwritten color is removed, and its palette entry with it
    ("COLOR BALL BLUE\nCOLOR BALL RED", ["SET_COLOR 1, 0"]),
    # a color that was visible must stay
    ("COLOR BALL BLUE\nWAIT 1 MS\nCOLOR BALL RED", ["SET_COLOR 1, 0", "WAIT 1", "SET_COLOR 1, 1"]),
    # new objects are already black
    ("COLOR BALL BLACK", []),
    # moving to the current position only takes time
    ("MOVE BALL TO (50, 100) IN 1 SECOND\nWAIT 1 SECOND", ["WAIT 2000"]),
    # the limit of one WAIT is 65535 ms
    ("WAIT 60 SECONDS\nWAIT 60 SECONDS", ["WAIT 60000", "WAIT 60000"]),
    ("REPEAT 1 TIMES\nWAIT 5 MS\nEND", ["WAIT 5"]),
    ("REPEAT 9 TIMES\nEND", []),
    # inside a loop the starting position is not known, so this MOVE must stay
    ("REPEAT 2 TIMES\nMOVE BALL TO (50, 100) IN 5 MS\nMOVE BALL TO (0, 0) IN 5 MS\nEND",
     ["LOOP_START 2", "MOVE 1, 50, 100, 5", "MOVE 1, 0, 0, 5", "LOOP_END"]),
    ("PARALLEL\nWAIT 5 MS\nTRACK\nEND\nEND", ["WAIT 5"]),
])
def test_optimizations(body, expected):
    assert code(compile_ok(CIRCLE + body))[1:-1] == expected


def test_optimized_palette_only_keeps_used_colors():
    assert compile_ok(f"{CIRCLE}COLOR BALL BLUE\nCOLOR BALL RED").palette == [(255, 0, 0)]


def test_colors_with_the_same_value_share_a_palette_entry():
    assert len(compile_ok(f"{CIRCLE}COLOR BALL GRAY\nWAIT 1 MS\nCOLOR BALL RED\nWAIT 1 MS\nCOLOR BALL GREY").palette) == 2


# ------------------------------------------------------------- bytecode
def test_sample_file_matches_the_specification_byte_for_byte():
    result = compile_ok(BALL)
    assert result.binary.hex(" ").upper() == (
        "4D 53 43 31 01 00 40 01 FA 00 01 00 1F 00 00 00 "   # header
        "FF 00 00 "                                          # palette
        "01 01 32 00 64 00 14 00 02 01 00 03 01 FA 00 64 00 D0 07 "
        "03 01 FA 00 C8 00 E8 03 06 E8 03 FF")
    metrics = result.metrics()
    assert (metrics["source_bytes"], metrics["payload"], metrics["file_bytes"]) == (143, 31, 50)


def test_negative_coordinates_are_signed_little_endian():
    assert bytes.fromhex("03 01 FF FF 00 80 01 00") in compile_ok(f"{CIRCLE}MOVE BALL TO (-1, -32768) IN 1 MS").binary


def test_format_version_depends_on_the_instructions_used():
    assert compile_ok(CIRCLE + "REPEAT 2 TIMES\nWAIT 1 MS\nEND").binary[4] == 1
    assert compile_ok(CIRCLE + "ROTATE BALL BY 9 DEGREES IN 1 MS").binary[4] == 2


def test_extended_instructions():
    result = compile_ok('CREATE TEXT T AT (1, 2) SIZE 9 VALUE "é"\nCREATE RECTANGLE R AT (3, 4) SIZE (5, 6)\n'
                        "MOVE R THROUGH (7, 8), (9, 10) IN 11 MS EASE OUT\nSCALE R TO 50 PERCENT IN 12 MS")
    assert result.binary[16:].hex(" ").upper() == (
        "05 01 01 00 02 00 09 00 02 C3 A9 04 02 03 00 04 00 05 00 06 00 "
        "0B 02 0C 02 0B 00 02 07 00 08 00 09 00 0A 00 0A 02 32 00 0C 00 FF")


def test_source_map_links_offsets_to_lines():
    assert compile_ok(BALL).source_map == [
        {"offset": 0, "line": 1}, {"offset": 8, "line": 2}, {"offset": 11, "line": 3},
        {"offset": 19, "line": 4}, {"offset": 27, "line": 5}, {"offset": 30, "line": 5}]


def test_empty_program_is_valid():
    assert compile_ok("").binary[16:] == b"\xff"


@pytest.mark.parametrize("path", sorted(EXAMPLES.glob("*.ms")), ids=lambda path: path.stem)
def test_examples(path):
    assert compile_source(path.read_text(encoding="utf-8")).ok == (path.stem != "errors")
