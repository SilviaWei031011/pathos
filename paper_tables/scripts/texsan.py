"""Sanitize Unicode/plain symbols in LaTeX table fragments for pdflatex."""
import re
REPL = [('×', '$\\times$'), ('ρ', '$\\rho$'), ('κ', '$\\kappa$'), ('α', '$\\alpha$'), ('≥', '$\\geq$'), ('≤', '$\\leq$'), ('−', '$-$'),
        ('10⁻⁴', '$10^{-4}$'), ('⁻', '$^{-}$'), ('…', '\\ldots{}'), ('·', '$\\cdot$'), ('≈', '$\\approx$'),
        (' < ', ' $<$ '), (' > ', ' $>$ ')]

def sanitize(s):
    # Preserve LaTeX range dashes (--); convert leading numeric minus signs before later math substitutions.
    s = re.sub(r'(?<![\w\\{^\-])-(?=\d)', '$-$', s)
    for a, b in REPL:
        s = s.replace(a, b)
    return s
