SHADCN_V3 = """<style>:root{--background:0 0% 100%;--foreground:222.2 84% 4.9%;--primary:222.2 47.4% 11.2%;
--ring:222.2 84% 4.9%;--radius:0.5rem}</style><p>본문</p>"""


def test_shadcn_defaults_untouched(run_signal):
    r = run_signal("S13", SHADCN_V3)
    assert r.strength == 1


def test_shadcn_partially_customized(run_signal):
    r = run_signal("S13", SHADCN_V3.replace("222.2 47.4% 11.2%", "24 95% 53%").replace("0.5rem", "1rem"))
    assert r.strength == 0.6


def test_tailwind_palette_only(run_signal):
    # indigo-500, emerald-500, rose-500, amber-400 (v3)
    html = "".join(f'<p style="color:{c}">글자</p>' for c in ("#6366f1", "#10b981", "#f43f5e", "#fbbf24"))
    assert run_signal("S13", html).strength == 1


def test_tailwind_v4_oklch_palette(run_signal):
    html = "".join(
        f'<p style="color:{c}">글자</p>'
        for c in ("oklch(58.5% 0.233 277.117)", "oklch(69.6% 0.17 162.48)", "oklch(64.5% 0.246 16.439)")
    )
    assert run_signal("S13", html).strength == 1


def test_custom_brand_colors(run_signal):
    html = "".join(f'<p style="color:{c}">글자</p>' for c in ("#c2410b", "#2b6e4f", "#7a3e9d", "#d4a017"))
    assert run_signal("S13", html).strength == 0


def test_no_vars_no_colors(run_signal):
    assert run_signal("S13", "<p>회색 글자만</p>").strength == 0
