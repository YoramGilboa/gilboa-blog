"""Point matplotlib's Calibri requests at Carlito.

Charts set ``font.family`` to Calibri. Carlito is the metric-compatible open
font. fontconfig aliases the name. Matplotlib matches the family stored in
the font file, so the alias alone does not change ``findfont``. This module
rewrites a Calibri request to Carlito. It does not ship Microsoft Calibri.
"""

from __future__ import annotations

_PATCHED = "_gilboa_calibri_carlito"


def retarget_families(families: list[str]) -> list[str]:
    updated: list[str] = []
    changed = False
    for family in families:
        if family.lower() == "calibri":
            updated.append("Carlito")
            changed = True
        else:
            updated.append(family)
    if not changed:
        return families
    return updated


def retarget_prop(prop):
    """Return prop, rewriting a Calibri family to Carlito."""
    if isinstance(prop, str):
        lower = prop.lower()
        if lower == "calibri" or lower.startswith("calibri:"):
            return "Carlito" + prop[len("calibri"):]
        return prop
    if isinstance(prop, (list, tuple)):
        families = [str(item) for item in prop]
        updated = retarget_families(families)
        if updated is families:
            return prop
        return type(prop)(updated)
    get_family = getattr(prop, "get_family", None)
    set_family = getattr(prop, "set_family", None)
    if get_family is None or set_family is None:
        return prop
    families = list(get_family())
    updated = retarget_families(families)
    if updated is not families:
        set_family(updated)
    return prop


def install() -> None:
    """Patch matplotlib if it is already importable. Safe to call twice."""
    try:
        import matplotlib.font_manager as font_manager
    except ImportError:
        return
    current = font_manager.FontManager.findfont
    if getattr(current, _PATCHED, False):
        return

    def findfont(self, prop, *args, **kwargs):
        return current(self, retarget_prop(prop), *args, **kwargs)

    setattr(findfont, _PATCHED, True)
    font_manager.FontManager.findfont = findfont
    # font_manager.py binds findfont = fontManager.findfont at import, so the
    # module global keeps the original method unless it is replaced too.
    if getattr(font_manager, "fontManager", None) is not None:
        font_manager.findfont = font_manager.fontManager.findfont


install()
