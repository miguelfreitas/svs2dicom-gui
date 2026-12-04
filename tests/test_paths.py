from src.core.paths import sanitize_component


def test_sanitize_removes_windows_invalid_characters():
    assert sanitize_component('A/B:C*D?E"F<G>H|I') == "A_B_C_D_E_F_G_H_I"
    assert sanitize_component("  name.  ") == "name"


def test_sanitize_reserved_names_and_empty():
    assert sanitize_component("CON") == "_CON"
    assert sanitize_component("com1.txt") == "_com1.txt"
    assert sanitize_component("   ") == "slide"


def test_sanitize_truncates():
    assert len(sanitize_component("x" * 200, max_length=20)) == 20
