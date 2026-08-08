from app.harvester import correct_typo_sku, looks_discontinued, names_differ, parse_novagen_html

SAMPLE_HTML = """
<div class="catalog">
  <div class="product-card" data-sku="NO-10009">
    <h2 class="product-name">Kit do izolacji RNA z krwi</h2>
    <p class="product-desc">Opis produktu.</p>
    <ul class="specs">
      <li>Przechowywanie: 4°C</li>
      <li>Zastosowania: diagnostyka</li>
    </ul>
  </div>
  <div class="product-card" data-sku="NO-10110">
    <h2 class="product-name">Startery losowe do RT</h2>
    <p class="product-desc">Bez listy specyfikacji.</p>
  </div>
  <div class="product-card" data-sku="NO-99999">
    <h2 class="product-name">Zestaw testowy</h2>
    <p class="product-desc">Produkt wycofywany z oferty.</p>
  </div>
</div>
"""


def test_parse_novagen_html_extracts_cards():
    cards = parse_novagen_html(SAMPLE_HTML)
    assert len(cards) == 3
    assert cards[0]["sku_raw"] == "NO-10009"
    assert cards[0]["name"] == "Kit do izolacji RNA z krwi"
    assert cards[0]["specs"] == {"Przechowywanie": "4°C", "Zastosowania": "diagnostyka"}


def test_parse_novagen_html_handles_card_without_specs():
    cards = parse_novagen_html(SAMPLE_HTML)
    assert cards[1]["specs"] == {}


def test_looks_discontinued():
    assert looks_discontinued("Produkt wycofywany z oferty.") is True
    assert looks_discontinued("Nowość w ofercie.") is False
    assert looks_discontinued(None) is False


def test_correct_typo_sku_fixes_look_alike_character():
    known = {"NO-10316", "NO-10009"}
    matched, corrected = correct_typo_sku("NO-103L6", known)
    assert matched == "NO-10316"
    assert corrected is True


def test_correct_typo_sku_returns_exact_match_without_correction_flag():
    known = {"NO-10316"}
    matched, corrected = correct_typo_sku("NO-10316", known)
    assert matched == "NO-10316"
    assert corrected is False


def test_correct_typo_sku_gives_up_when_no_unique_candidate():
    known = {"NO-10009"}
    matched, corrected = correct_typo_sku("XX-99999", known)
    assert matched is None
    assert corrected is False


def test_correct_typo_sku_fixes_transposition_via_edit_distance_fallback():
    # "13" swapped to "31" - not a look-alike substitution, only the general fallback catches it.
    known = {"NO-10316", "NO-10009"}
    matched, corrected = correct_typo_sku("NO-10136", known)
    assert matched == "NO-10316"
    assert corrected is True


def test_correct_typo_sku_fixes_missing_character_via_edit_distance_fallback():
    known = {"NO-10316", "NO-10009"}
    matched, corrected = correct_typo_sku("NO-1036", known)
    assert matched == "NO-10316"
    assert corrected is True


def test_correct_typo_sku_fixes_arbitrary_digit_substitution_not_in_lookalike_map():
    # "9" -> "3" isn't in the look-alike table, but is still a single edit away.
    known = {"NO-10316", "NO-10009"}
    matched, corrected = correct_typo_sku("NO-10319", known)
    assert matched == "NO-10316"
    assert corrected is True


def test_correct_typo_sku_rejects_ambiguous_fallback_match():
    # Both known SKUs are exactly distance 1 from the input - reject rather than guess.
    known = {"NO-10316", "NO-10317"}
    matched, corrected = correct_typo_sku("NO-1031X", known)
    assert matched is None
    assert corrected is False


def test_names_differ_ignores_polish_diacritics_and_case():
    assert names_differ("Czytnik płytek ELISA", "Czytnik plytek ELISA") is False
    assert names_differ("  Mix Do PCR 2x ", "mix do pcr 2x") is False


def test_names_differ_flags_genuinely_different_names():
    assert names_differ("Mix PCR 2x Universal", "Mix do PCR 2x") is True
