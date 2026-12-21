from sheet import Sheet

def ev(formula, **cells):
    s = Sheet()
    for k, v in cells.items():
        s.set(k, v)
    s.set("Z99", formula)
    return s.get("Z99")

def test_precedence(): assert ev("=1+2*3") == 7 and ev("=(1+2)*3") == 9
def test_unary_power(): assert ev("=-2^2") == -4
def test_power_right(): assert ev("=2^3^2") == 512
def test_power_negative_exponent(): assert ev("=2^-1") == 0.5
def test_double_minus(): assert ev("=3--2") == 5
def test_left_assoc(): assert ev("=10-4-3") == 3 and ev("=100/10/2") == 5
def test_compare(): assert ev("=1+1=2") is True and ev("=3<>3") is False and ev("=2<=1") is False
def test_concat(): assert ev("=1&2") == "12" and ev('=(4/2)&"x"') == "2x"
def test_concat_looser_than_plus(): assert ev('=1+2&"a"') == "3a"
def test_concat_empty(): assert ev('=A1&"x"') == "x"
def test_empty_is_zero(): assert ev("=A1+5") == 5
def test_text_arith(): assert ev("=A1+1", A1="hi") == "#VALUE!"
def test_range_ignores_text(): assert ev("=SUM(A1:B2)", A1=1, A2="x", B1=3) == 4
def test_count(): assert ev("=COUNT(A1:A4)", A1=1, A2="x", A3=2.5) == 2
def test_avg_none(): assert ev("=AVERAGE(A1:A3)") == "#DIV/0!"
def test_min_max_none(): assert ev("=MIN(A1:A3)") == 0 and ev("=MAX(A1:A3)") == 0
def test_mixed_args(): assert ev("=sum(A1:A2, 10, A1*2)", A1=1, A2=2) == 15
def test_range_error(): assert ev("=SUM(A1:A2)", A1=1, A2="=1/0") == "#DIV/0!"
def test_left_error_wins(): assert ev("=A1+A2", A1="=FOO(1)", A2="=1/0") == "#NAME?"
def test_div_zero(): assert ev("=1/0") == "#DIV/0!"
def test_name(): assert ev("=NOPE(1)") == "#NAME?"
def test_parse_error(): assert ev("=1+") == "#VALUE!" and ev("=(1") == "#VALUE!"
def test_if_lazy(): assert ev("=IF(1=1, 5, 1/0)") == 5 and ev("=IF(1=2, 1/0, 6)") == 6
def test_if_error_cond(): assert ev("=IF(1/0, 1, 2)") == "#DIV/0!"
def test_if_lazy_cycle():
    s = Sheet(); s.set("A1", "=IF(1=1, 7, A1)"); assert s.get("A1") == 7
def test_self_cycle(): assert ev("=Z99+1") == "#CYCLE!"
def test_cycle_dependent():
    s = Sheet(); s.set("A1", "=B1"); s.set("B1", "=A1"); s.set("C1", "=A1+1")
    assert [s.get(c) for c in ("A1", "B1", "C1")] == ["#CYCLE!"] * 3
def test_cycle_recovers():
    s = Sheet(); s.set("A1", "=B1"); s.set("B1", "=A1"); s.get("A1"); s.set("B1", 4)
    assert s.get("A1") == 4
def test_updates():
    s = Sheet(); s.set("A1", 1); s.set("B1", "=A1*2"); assert s.get("B1") == 2
    s.set("a1", 5); assert s.get("b1") == 10
    s.set("A1", None); assert s.get("B1") == 0 and s.get("A1") is None
def test_long_chain():
    s = Sheet(); s.set("A1", 1)
    for i in range(2, 5001): s.set(f"A{i}", f"=A{i-1}+1")
    assert s.get("A5000") == 5000
def test_long_chain_reverse():
    s = Sheet()
    for i in range(5000, 1, -1): s.set(f"A{i}", f"=A{i-1}+1")
    s.set("A1", 1); assert s.get("A5000") == 5000
def test_diamond_fast():
    s = Sheet(); s.set("A1", 1)
    for i in range(2, 60): s.set(f"A{i}", f"=A{i-1}+A{i-1}")
    assert s.get("A59") == 2 ** 58
def test_multi_letter(): assert ev("=SUM(Z1:AB1)", Z1=1, AA1=2, AB1=4) == 7
